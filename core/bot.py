from telegram import BotCommand
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from core.config import TELEGRAM_BOT_TOKEN
from core import handlers, todo, reminders, expenses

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
        print(f"Failed to set command menu: {exc}")


async def error_handler(update, context):
    print(f"Error while handling update: {context.error}", exc_info=True)
    message = update.effective_message if update else None
    if message is not None:
        try:
            await message.reply_text("Something went wrong. Please try again.")
        except Exception:  # noqa: BLE001
            pass


def build_application() -> Application:
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", handlers.start))
    application.add_handler(CommandHandler("help", handlers.help_cmd))
    application.add_handler(CommandHandler("tz", handlers.tz_cmd))
    application.add_handler(CommandHandler("todo", todo.todo_cmd))
    application.add_handler(CommandHandler("remind", reminders.remind_cmd))
    application.add_handler(CommandHandler("reminders", reminders.reminders_cmd))
    application.add_handler(CommandHandler("unremind", reminders.unremind_cmd))
    application.add_handler(CommandHandler("expense", expenses.expense_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.chat_message))

    application.add_error_handler(error_handler)

    return application
