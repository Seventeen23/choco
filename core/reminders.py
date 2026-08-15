import re
from datetime import datetime, timedelta, timezone as dt_timezone

from telegram import Update
from telegram.ext import ContextTypes

from core import db
from core.auth import current_user, restrict
from core.timezone import add_months, parse_utc, user_tz, user_tz_name

REMIND_USAGE = (
    "Usage:\n"
    "/remind HH:MM <message>  (daily)\n"
    "/remind [YYYY-]MM-DD [HH:MM] <message>  (one-time, year defaults to current)\n"
    "  dates also accept aug/august/8/08, e.g. '08-16 09:30', 'aug 16 09:30', '8/16'\n"
    "/remind every <weekday> [HH:MM] <message>  (weekly)\n"
    "/remind every month [HH:MM] <message>  (monthly)\n"
    "/remind every N days [HH:MM] <message>  (every N days)\n"
    "If no time is given it defaults to 7:00 AM."
)

_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_WEEKDAYS_FULL = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_DEFAULT_HH, _DEFAULT_MM = 7, 0


def parse_time(text: str) -> tuple[int, int] | None:
    """Parse '20:00', '8:00', '8am', '8 pm', '0800' -> (hour, minute) or None."""
    text = (text or "").strip().lower()
    if not text:
        return None
    text = re.sub(r"^\s*at\s+", "", text)
    match = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", text)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    ap = match.group(3)
    if ap:
        if not 1 <= hour <= 12:
            return None
        if ap == "pm" and hour < 12:
            hour += 12
        elif ap == "am" and hour == 12:
            hour = 0
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def _weekday_index(word: str) -> int | None:
    key = word.lower()
    if key in _WEEKDAYS:
        return _WEEKDAYS[key]
    if key in _WEEKDAYS_FULL:
        return _WEEKDAYS_FULL[key]
    for code in _WEEKDAYS:
        if key.startswith(code) and key[len(code):].endswith("day"):
            return _WEEKDAYS[code]
    return None


def recurring_label(recurring: str | None) -> str:
    if recurring == "daily":
        return " (daily)"
    if recurring == "weekly":
        return " (weekly)"
    if recurring == "monthly":
        return " (monthly)"
    if recurring and recurring.startswith("every_"):
        return f" (every {recurring.split('_', 1)[1]} days)"
    return ""


def reminder_set_text(run_utc, recurring, tz, tz_name, message) -> str:
    local = run_utc.astimezone(tz)
    if recurring == "daily":
        return f"⏰ Daily reminder set for {local:%I:%M %p} {tz_name}: {message}"
    if recurring == "weekly":
        return f"⏰ Weekly reminder set for {local:%A} at {local:%I:%M %p} {tz_name}: {message}"
    if recurring == "monthly":
        return f"⏰ Monthly reminder set for day {local.day} at {local:%I:%M %p} {tz_name}: {message}"
    if recurring and recurring.startswith("every_"):
        n = recurring.split("_", 1)[1]
        return f"⏰ Reminder every {n} days at {local:%I:%M %p} {tz_name}: {message}"
    return f"⏰ One-time reminder set for {local:%Y-%m-%d %I:%M %p} {tz_name}: {message}"


def _split_time(token: str | None) -> tuple[int, int]:
    if not token:
        return _DEFAULT_HH, _DEFAULT_MM
    match = re.match(r"^(\d{1,2}):(\d{2})$", token.strip())
    if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        raise ValueError("bad time")
    return int(match.group(1)), int(match.group(2))


def _build_one_time(year: int, month: int, day: int, hh: int, mm: int, tz) -> datetime:
    try:
        naive = datetime(year, month, day, hh, mm)
    except ValueError:
        raise ValueError("bad date")
    return naive.replace(tzinfo=tz).astimezone(dt_timezone.utc)


def _parse_one_time(when: str, now_local: datetime, tz) -> datetime | None:
    """Parse a one-time date. Accepts 'YYYY-MM-DD HH:MM', 'MM-DD HH:MM',
    '8/16 09:30', 'aug 16', '16 august 09:30', 'aug 16, 2026 09:30' ...
    A missing year defaults to the current year; a missing time to 7:00 AM.
    Returns UTC datetime or None if not a recognizable date."""
    text = when.strip()
    try:
        m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\s+(\d{1,2}:\d{2}))?$", text)
        if m:
            year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
            hh, mm = _split_time(m.group(4))
            return _build_one_time(year, month, day, hh, mm, tz)

        m = re.match(r"^(\d{1,2})[-/](\d{1,2})(?:\s+(\d{1,2}:\d{2}))?$", text)
        if m:
            month, day = int(m.group(1)), int(m.group(2))
            hh, mm = _split_time(m.group(3))
            return _build_one_time(now_local.year, month, day, hh, mm, tz)

        m = re.match(
            r"^(?:([a-z]{3,9})[\s,]+(\d{1,2})(?:st|nd|rd|th)?|"
            r"(\d{1,2})(?:st|nd|rd|th)?[\s,]+([a-z]{3,9}))"
            r"(?:[\s,]+(\d{4}))?(?:[\s,]+(\d{1,2}:\d{2}))?$",
            text, re.IGNORECASE,
        )
        if m:
            name = (m.group(1) or m.group(4)).lower()
            day = int(m.group(2) or m.group(3))
            month = _MONTHS.get(name)
            if month is None or not 1 <= day <= 31:
                return None
            year = int(m.group(5)) if m.group(5) else now_local.year
            hh, mm = _split_time(m.group(6))
            return _build_one_time(year, month, day, hh, mm, tz)
    except ValueError:
        return None
    return None


def parse_reminder_when(when: str, message: str, tz) -> tuple[datetime, str | None]:
    """Parse a remind time spec. Returns (utc_datetime, recurring) where recurring
    is None | 'daily' | 'weekly' | 'monthly' | 'every_N' (N = days)."""
    when = when.strip()
    now_local = datetime.now(tz)

    one_time = _parse_one_time(when, now_local, tz)
    if one_time is not None:
        return one_time, None

    # Split a trailing time off the body.
    parts = when.split()
    parsed = parse_time(" ".join(parts[-2:]))
    body_parts = parts
    if parsed is None:
        parsed = parse_time(parts[-1])
        if parsed is not None:
            body_parts = parts[:-1]
    else:
        body_parts = parts[:-2]
    body = " ".join(body_parts).strip()
    tm = parsed

    # Daily: HH:MM (or 'every day')
    if (tm and not body) or body.lower() in ("every day", "day", "daily"):
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if run_local <= now_local:
            run_local += timedelta(days=1)
        return run_local.astimezone(dt_timezone.utc), "daily"

    # Weekly: 'every <weekday>' / '<weekday>'
    low = body.lower().replace("every ", "", 1).replace("on ", "", 1).strip()
    wd = _weekday_index(low) if low else None
    if wd is not None:
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        days_ahead = (wd - now_local.weekday()) % 7
        if days_ahead == 0:
            run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if tm is None or run_local <= now_local:
                days_ahead = 7
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(days=days_ahead)
        return run_local.astimezone(dt_timezone.utc), "weekly"

    # Monthly: 'every month' / 'monthly'
    if low in ("month", "monthly"):
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if run_local <= now_local:
            run_local = add_months(run_local, 1)
        return run_local.astimezone(dt_timezone.utc), "monthly"

    # Every N days/weeks or 'every other day'
    match = re.match(r"^(?:every\s+)?(?:other|(\d+))\s*(day|days|week|weeks)$", low)
    if match:
        n = int(match.group(1)) if match.group(1) else 2
        if match.group(2).startswith("week"):
            n *= 7
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(days=n)
        return run_local.astimezone(dt_timezone.utc), f"every_{n}"

    raise ValueError(f"Unrecognized reminder time: {when!r}")


@restrict
async def remind_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    args = context.args
    if not args:
        await update.message.reply_text(REMIND_USAGE)
        return

    tz = user_tz(user)
    tz_name = user_tz_name(user)
    now_local = datetime.now(tz)

    when = None
    when_len = 0
    for i in range(1, min(len(args), 5) + 1):
        candidate = " ".join(args[:i])
        try:
            parse_reminder_when(candidate, "x", tz)
        except ValueError:
            continue
        if i > when_len:
            when = candidate
            when_len = i
    if when is None:
        await update.message.reply_text(f"Couldn't parse that. {REMIND_USAGE}")
        return

    message = " ".join(args[when_len:]).strip()
    if not message:
        await update.message.reply_text(f"Couldn't parse that. {REMIND_USAGE}")
        return

    try:
        run_utc, recurring = parse_reminder_when(when, message, tz)
    except ValueError:
        await update.message.reply_text(f"Couldn't parse that. {REMIND_USAGE}")
        return

    if recurring is None and run_utc.astimezone(tz) <= now_local:
        await update.message.reply_text("That time is in the past. ⏳")
        return

    db.add_reminder(user["id"], message, run_utc, recurring=recurring)
    await update.message.reply_text(reminder_set_text(run_utc, recurring, tz, tz_name, message))


@restrict
async def reminders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    tz = user_tz(user)
    tz_name = user_tz_name(user)
    items = db.list_reminders(user["id"])
    if not items:
        await update.message.reply_text("No upcoming reminders.")
        return

    lines = []
    for r in items:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        suffix = recurring_label(r["recurring"])
        lines.append(f"#{r['id']} — {local:%Y-%m-%d %I:%M %p} {tz_name} — {r['message']}{suffix}")
    await update.message.reply_text("*Upcoming reminders:*\n" + "\n".join(lines), parse_mode="Markdown")


@restrict
async def unremind_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text("Usage: /unremind <id>")
        return
    ok = db.delete_reminder(user["id"], int(args[0]))
    await update.message.reply_text("Cancelled ❌" if ok else "Couldn't find that reminder.")
