"""
Easiest way to run the bot on your own computer while developing —
no public URL / ngrok / webhook needed.

    python poll.py
"""
import asyncio
import logging

from core.bot import build_application, set_commands
from core.scheduler import start_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main():
    application = build_application()
    await application.initialize()
    await application.bot.delete_webhook()  # make sure webhook mode isn't also active
    await application.start()
    await set_commands(application.bot)
    start_scheduler(application)

    await application.updater.start_polling()
    logging.getLogger(__name__).info("Bot is running (polling). Press Ctrl+C to stop.")

    try:
        await asyncio.Event().wait()
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
