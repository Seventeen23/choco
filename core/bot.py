import logging

from telegram import BotCommand
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from core.callbacks import register as register_callbacks
from core.config import TELEGRAM_BOT_TOKEN
from core.handlers import (
    expense_cmd,
    help_cmd,
    remind_cmd,
    reminders_cmd,
    start,
    todo_cmd,
    tz_cmd,
    unremind_cmd,
)
from core.handlers.basic import chat_message, voice_message

logger = logging.getLogger(__name__)

COMMANDS = [
    BotCommand("start", "Start the bot"),
    BotCommand("help", "Show help"),
    BotCommand("tz", "Set your timezone"),
    BotCommand("todo", "Manage tasks"),
    BotCommand("remind", "Set a reminder"),
    BotCommand("reminders", "List reminders"),
    BotCommand("unremind", "Cancel a reminder"),
    BotCommand("expense", "Track spending"),
]


async def set_commands(bot) -> None:
    try:
        await bot.set_my_commands(COMMANDS)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to set command menu: %s", exc)


async def error_handler(update, context):
    logger.error("Error while handling update", exc_info=context.error)
    message = update.effective_message if update else None
    if message is not None:
        try:
            await message.reply_text("Something went wrong. Please try again.")
        except Exception:  # noqa: BLE001
            pass


def build_application() -> Application:
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_cmd))
    application.add_handler(CommandHandler("tz", tz_cmd))
    application.add_handler(CommandHandler("todo", todo_cmd))
    application.add_handler(CommandHandler("remind", remind_cmd))
    application.add_handler(CommandHandler("reminders", reminders_cmd))
    application.add_handler(CommandHandler("unremind", unremind_cmd))
    application.add_handler(CommandHandler("expense", expense_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat_message))
    application.add_handler(MessageHandler(filters.VOICE, voice_message))
    register_callbacks(application)

    application.add_error_handler(error_handler)

    return application
