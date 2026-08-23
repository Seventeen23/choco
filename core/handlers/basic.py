from datetime import datetime

from telegram import Update
from telegram.ext import ContextTypes

from core import ai, db
from core.auth import current_user, restrict
from core.timeutil import tz_from_string, user_tz, user_tz_name

HELP_TEXT = (
    "*Choco Bot*\n\n"
    "*Timezone*\n"
    "/tz — show your timezone\n"
    "/tz <name> — set it (IANA name, e.g. Asia/Singapore, or offset, e.g. UTC+8)\n\n"
    "*Todo*\n"
    "/todo add <text> — add a task\n"
    "/todo list — show open tasks\n"
    "/todo done <id> — mark task done\n"
    "/todo del <id> — delete a task\n"
    "/todo clear — delete all your tasks\n\n"
    "*Reminders*\n"
    "/remind HH:MM <message> — daily reminder\n"
    "/remind [YYYY-]MM-DD [HH:MM] <message> — one-time reminder (year defaults to current; "
    "date also accepts 'aug 16', '8/16')\n"
    "/remind every friday [HH:MM] <message> — weekly reminder\n"
    "/remind every month [HH:MM] <message> — monthly reminder\n"
    "/remind every N days [HH:MM] <message> — every N days\n"
    "/reminders — list upcoming reminders\n"
    "/unremind <id> — cancel a reminder\n\n"
    "*Money*\n"
    "/expense add <amount> <category> [note] — log an expense\n"
    "/expense today|week|month — spending summary\n"
    "/expense undo — remove the latest expense\n\n"
    "Anything else you type goes straight to chat with me."
)


@restrict
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await current_user(update)
    await update.message.reply_text(
        "Hey! I'm your personal assistant. Send /help to see everything I can do, "
        "or just talk to me normally."
    )


@restrict
async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode="Markdown")


@restrict
async def tz_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    args = context.args

    if not args:
        tz = user_tz(user)
        now = datetime.now(tz)
        await update.message.reply_text(
            f"Your timezone is {user_tz_name(user)}. Current local time: {now:%Y-%m-%d %I:%M %p}."
        )
        return

    name = " ".join(args).strip().upper()
    tz = tz_from_string(name)
    if tz is None:
        await update.message.reply_text(
            "Invalid timezone. Use an IANA name (e.g. Asia/Singapore) or a UTC offset (e.g. UTC+8)."
        )
        return

    db.set_timezone(user["id"], name)
    now = datetime.now(tz)
    await update.message.reply_text(f"Timezone set to {name}. Current local time: {now:%Y-%m-%d %I:%M %p}.")


@restrict
async def chat_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    text = update.message.text
    await update.message.chat.send_action("typing")
    reply = await ai.chat_reply(user, text)
    await update.message.reply_text(reply)
