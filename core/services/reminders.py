import re
from datetime import UTC, datetime, timedelta

from core import db
from core.timeutil import add_months, parse_utc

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
_WEEKDAYS_FULL = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_DEFAULT_HH, _DEFAULT_MM = 7, 0


# ---------- pure parsing ----------

def parse_time(text: str) -> tuple[int, int] | None:
    """Parse '20:00', '8:00', '8am', '8 pm' -> (hour, minute) or None."""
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
        raise ValueError("bad date") from None
    return naive.replace(tzinfo=tz).astimezone(UTC)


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


def parse_reminder_when(
    when: str, message: str, tz, default_daily: bool = False, *, now=None
) -> tuple[datetime, str | None]:
    """Parse a remind time spec. Returns (utc_datetime, recurring) where recurring
    is None | 'daily' | 'weekly' | 'monthly' | 'every_N' (N = days).

    A bare 'HH:MM' is one-time (today, or tomorrow once the time has passed)
    unless default_daily is True — the slash command keeps its documented
    '/remind HH:MM = every day' behaviour."""
    when = when.strip()
    now_local = now or datetime.now(tz)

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

    # Bare time with no other words.
    if tm and not body:
        run_local = now_local.replace(hour=tm[0], minute=tm[1], second=0, microsecond=0)
        if run_local <= now_local:
            run_local += timedelta(days=1)
        return run_local.astimezone(UTC), "daily" if default_daily else None

    # Daily: 'every day' / 'daily'
    if body.lower() in ("every day", "day", "daily"):
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if run_local <= now_local:
            run_local += timedelta(days=1)
        return run_local.astimezone(UTC), "daily"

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
        return run_local.astimezone(UTC), "weekly"

    # Monthly: 'every month' / 'monthly'
    if low in ("month", "monthly"):
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if run_local <= now_local:
            run_local = add_months(run_local, 1)
        return run_local.astimezone(UTC), "monthly"

    # Every N days/weeks or 'every other day'
    match = re.match(r"^(?:every\s+)?(?:other|(\d+))\s*(day|days|week|weeks)$", low)
    if match:
        n = int(match.group(1)) if match.group(1) else 2
        if match.group(2).startswith("week"):
            n *= 7
        hh, mm = tm or (_DEFAULT_HH, _DEFAULT_MM)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(days=n)
        return run_local.astimezone(UTC), f"every_{n}"

    raise ValueError(f"Unrecognized reminder time: {when!r}")


def next_occurrence(remind_at: datetime, recurring: str | None) -> datetime | None:
    """Next fire time after `remind_at` for a recurring reminder."""
    if recurring == "daily":
        return remind_at + timedelta(days=1)
    if recurring == "weekly":
        return remind_at + timedelta(days=7)
    if recurring == "monthly":
        return add_months(remind_at, 1)
    if recurring and recurring.startswith("every_"):
        n = int(recurring.split("_", 1)[1])
        return remind_at + timedelta(days=n)
    return None


# ---------- operations (shared by /commands and AI tools) ----------

class PastTimeError(ValueError):
    """A one-time reminder was scheduled in the past."""


def upcoming(user_id: int) -> list[dict]:
    return db.list_reminders(user_id)


def set_from_spec(
    user_id: int, when: str, message: str, tz, allow_past: bool = True,
    default_daily: bool = False,
) -> tuple[datetime, str | None]:
    """Validate + parse + persist a new reminder. Raises ValueError on bad input.

    One-time reminders in the past are rejected unless allow_past is True.
    default_daily=True keeps the slash-command behaviour where a bare 'HH:MM'
    means every day; natural-language calls default to a one-time reminder."""
    if not when.strip() or not message.strip():
        raise ValueError("both the time and the message are required")
    run_utc, recurring = parse_reminder_when(when, message, tz, default_daily=default_daily)
    if not allow_past and recurring is None and run_utc <= datetime.now(UTC):
        raise PastTimeError("that time is in the past")
    db.add_reminder(user_id, message, run_utc, recurring=recurring)
    return run_utc, recurring


def update_from_spec(
    user_id: int, reminder_id: int, when: str, message: str, tz,
    default_daily: bool = False,
) -> bool:
    """Change an existing reminder's time and/or message. Raises ValueError on bad input."""
    if not when and not message:
        raise ValueError("provide a new time and/or message")
    new_at = recurring = None
    if when:
        new_at, recurring = parse_reminder_when(when, message, tz, default_daily=default_daily)
    return db.update_reminder(
        user_id,
        reminder_id,
        remind_at=new_at,
        message=message or None,
        recurring=recurring,
    )


def cancel(user_id: int, reminder_id: int) -> bool:
    return db.delete_reminder(user_id, reminder_id)


def delete_all(user_id: int) -> int:
    return db.delete_all_reminders(user_id)


def query(
    user_id: int,
    tz,
    time_spec: str = "",
    date_spec: str = "",
    keyword: str = "",
) -> list[dict] | None:
    """Filter upcoming reminders by local time/date/keyword. None means 'no filters given'."""
    items = upcoming(user_id)
    time_spec = (time_spec or "").strip()
    date_spec = (date_spec or "").strip()
    keyword = (keyword or "").strip().lower()
    if not (time_spec or date_spec or keyword):
        return None
    matches = []
    for r in items:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        hit = True
        if time_spec:
            parsed = parse_time(time_spec)
            if parsed is None or local.hour != parsed[0] or local.minute != parsed[1]:
                hit = False
        if date_spec and hit:
            if local.date().isoformat() != date_spec:
                hit = False
        if keyword and hit:
            if keyword not in r["message"].lower():
                hit = False
        if hit:
            matches.append(r)
    return matches
