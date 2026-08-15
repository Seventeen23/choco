from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from telegram.ext import Application

from core import db
from core.morning import morning_routine
from core.timezone import add_months


def next_occurrence(remind_at: datetime, recurring: str | None) -> datetime | None:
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

            next_time = next_occurrence(
                datetime.fromisoformat(reminder["remind_at"]), reminder["recurring"]
            )
            if next_time is not None:
                db.reschedule_reminder(reminder["id"], next_time)
            else:
                db.mark_reminder_sent(reminder["id"])

    scheduler.add_job(check_reminders, "interval", seconds=60, id="reminder_check")
    scheduler.add_job(morning_routine, CronTrigger(minute="*"), args=[application], id="morning_check")
    scheduler.start()
    return scheduler
