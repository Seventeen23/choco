from datetime import datetime, timedelta, timezone as dt_timezone

from telegram import Update
from telegram.ext import ContextTypes

from core import db
from core.auth import current_user, restrict
from core.timezone import parse_utc, user_tz, user_tz_name

REMIND_USAGE = (
    "Usage:\n"
    "/remind HH:MM <message>  (daily)\n"
    "/remind YYYY-MM-DD HH:MM <message>  (one-time)"
)


def parse_reminder_when(when: str, message: str, tz) -> tuple[datetime, str | None]:
    """Parse a remind time spec. Returns (utc_datetime, recurring)."""
    when = when.strip()
    message = message.strip()

    # One-time format: YYYY-MM-DD HH:MM
    try:
        naive = datetime.strptime(when, "%Y-%m-%d %H:%M")
        if not message:
            raise ValueError
        run_utc = naive.replace(tzinfo=tz).astimezone(dt_timezone.utc)
        return run_utc, None
    except ValueError:
        pass

    # Daily format: HH:MM
    try:
        hh, mm = map(int, when.split(":"))
        if not message:
            raise ValueError
        now_local = datetime.now(tz)
        run_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if run_local <= now_local:
            run_local += timedelta(days=1)
        run_utc = run_local.astimezone(dt_timezone.utc)
        return run_utc, "daily"
    except ValueError:
        raise ValueError(f"Unrecognized reminder time: {when!r}")


@restrict
async def remind_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    args = context.args
    if len(args) < 2:
        await update.message.reply_text(REMIND_USAGE)
        return

    tz = user_tz(user)
    tz_name = user_tz_name(user)
    now_local = datetime.now(tz)

    # One-time format: /remind YYYY-MM-DD HH:MM <message>
    if "-" in args[0] and len(args) >= 2:
        when = f"{args[0]} {args[1]}"
        message = " ".join(args[2:]).strip()
        try:
            run_utc, recurring = parse_reminder_when(when, message, tz)
        except ValueError:
            await update.message.reply_text(f"Couldn't parse that. {REMIND_USAGE}")
            return
        run_local = run_utc.astimezone(tz)
        if run_local <= now_local:
            await update.message.reply_text("That time is in the past. ⏳")
            return
        db.add_reminder(user["id"], message, run_utc, recurring=recurring)
        await update.message.reply_text(
            f"⏰ One-time reminder set for {run_local:%Y-%m-%d %I:%M %p} {tz_name}: {message}"
        )
        return

    # Daily format: /remind HH:MM <message>
    try:
        hh, mm = map(int, args[0].split(":"))
        message = " ".join(args[1:]).strip()
        run_utc, recurring = parse_reminder_when(args[0], message, tz)
    except ValueError:
        await update.message.reply_text(f"Couldn't parse that. {REMIND_USAGE}")
        return
    db.add_reminder(user["id"], message, run_utc, recurring=recurring)
    hh12 = hh % 12 or 12
    ap = "am" if hh < 12 else "pm"
    await update.message.reply_text(
        f"⏰ Daily reminder set for {hh12}:{mm:02d} {ap} {tz_name}: {message}"
    )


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
        suffix = " (daily)" if r["recurring"] else ""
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
