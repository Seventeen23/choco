from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from telegram.ext import Application

from core import db
from core.morning import morning_routine


def start_scheduler(application: Application) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()

    async def check_reminders():
        for reminder in db.due_reminders():
            telegram_id = reminder["users"]["telegram_id"]
            try:
                await application.bot.send_message(chat_id=telegram_id, text=f"⏰ {reminder['message']}")
            except Exception as exc:  # noqa: BLE001
                print(f"Failed to send reminder {reminder['id']}: {exc}")
                continue

            if reminder["recurring"] == "daily":
                next_time = datetime.fromisoformat(reminder["remind_at"]) + timedelta(days=1)
                db.reschedule_daily(reminder["id"], next_time)
            else:
                db.mark_reminder_sent(reminder["id"])

    scheduler.add_job(check_reminders, "interval", seconds=60, id="reminder_check")
    scheduler.add_job(morning_routine, CronTrigger(minute="*"), args=[application], id="morning_check")
    scheduler.start()
    return scheduler
