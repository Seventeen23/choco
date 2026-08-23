from telegram import Update
from telegram.ext import ContextTypes

from core.auth import current_user, restrict
from core.services import reminders
from core.services.reminders import REMIND_USAGE, recurring_label, reminder_set_text
from core.timeutil import parse_utc, user_tz, user_tz_name


@restrict
async def remind_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    args = context.args
    if not args:
        await update.message.reply_text(REMIND_USAGE)
        return

    tz = user_tz(user)
    tz_name = user_tz_name(user)

    when = None
    when_len = 0
    for i in range(1, min(len(args), 5) + 1):
        candidate = " ".join(args[:i])
        try:
            reminders.parse_reminder_when(candidate, "x", tz)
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
        run_utc, recurring = reminders.set_from_spec(
            user["id"], when, message, tz, allow_past=False, default_daily=True
        )
    except reminders.PastTimeError:
        await update.message.reply_text("That time is in the past. ⏳")
        return
    except ValueError:
        await update.message.reply_text(f"Couldn't parse that. {REMIND_USAGE}")
        return

    await update.message.reply_text(reminder_set_text(run_utc, recurring, tz, tz_name, message))


@restrict
async def reminders_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    tz = user_tz(user)
    tz_name = user_tz_name(user)
    items = reminders.upcoming(user["id"])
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
    ok = reminders.cancel(user["id"], int(args[0]))
    await update.message.reply_text("Cancelled ❌" if ok else "Couldn't find that reminder.")
