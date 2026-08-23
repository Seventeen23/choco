import re
import tempfile
from datetime import datetime
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes

from core import ai, db
from core.ai.speech import TranscribeError, transcribe
from core.auth import current_user, restrict
from core.timeutil import tz_from_string, user_tz, user_tz_name

HELP_TEXT = (
    "*Choco Bot*\n\n"
    "*Timezone*\n"
    "/tz — show your timezone and weather city\n"
    "/tz <name> [city] — set timezone (IANA name or UTC offset) and optionally your city "
    "for the morning weather, e.g. /tz Asia/Manila Davao\n\n"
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
    "Anything else you type goes straight to chat with me. "
    "Voice notes work too — I'll listen and reply. 🎙️"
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
        city_note = f" Weather city: {user['city']}." if user.get("city") else ""
        await update.message.reply_text(
            f"Your timezone is {user_tz_name(user)}. Current local time: {now:%Y-%m-%d %I:%M %p}.{city_note}"
        )
        return

    # Longest prefix that parses as a timezone; the rest is the weather city.
    matched = None
    for i in range(len(args), 0, -1):
        candidate = " ".join(args[:i])
        tz = tz_from_string(candidate)
        if tz is not None:
            matched = (candidate, tz, args[i:])
            break
    if matched is None:
        await update.message.reply_text(
            "Invalid timezone. Use an IANA name (e.g. Asia/Singapore) or a UTC offset (e.g. UTC+8)."
        )
        return

    raw_name, tz, city_parts = matched
    # Store offsets in a canonical uppercase form; keep IANA names as typed.
    name = raw_name.upper() if re.fullmatch(r"(?:UTC|GMT)?[+-].*", raw_name, re.IGNORECASE) else raw_name
    db.set_timezone(user["id"], name)

    reply = f"Timezone set to {name}. Current local time: {datetime.now(tz):%Y-%m-%d %I:%M %p}."
    city = " ".join(city_parts).strip()
    if city:
        db.set_city(user["id"], city)
        reply += f" Weather city set to {city}. ☀️"
    await update.message.reply_text(reply)


@restrict
async def chat_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    text = update.message.text
    await update.message.chat.send_action("typing")
    reply = await ai.chat_reply(user, text)
    await update.message.reply_text(reply)


@restrict
async def voice_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    await update.message.chat.send_action("typing")

    fd, tmp_path = tempfile.mkstemp(suffix=".ogg")
    Path(tmp_path).unlink()  # let PTB create the file itself
    try:
        voice_file = await update.message.voice.get_file()
        await voice_file.download_to_drive(custom_path=tmp_path)
        try:
            text = await transcribe(tmp_path)
        except TranscribeError:
            await update.message.reply_text(
                "I couldn't listen to that right now — is a Groq API key set? 🙀"
            )
            return
        if not text:
            await update.message.reply_text("I couldn't make out any words there. 🔉")
            return
        reply = await ai.chat_reply(user, text)
        await update.message.reply_text(f'🗣️ "{text}"\n\n{reply}')
    finally:
        Path(tmp_path).unlink(missing_ok=True)
