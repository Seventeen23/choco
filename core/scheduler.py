import logging
from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application

from core import db
from core.checkins import evening_sweep, noon_sweep, weekly_digest_sweep
from core.morning import morning_routine
from core.services.reminders import next_occurrence

logger = logging.getLogger(__name__)

_CATCHUP_CAP = 3660  # safety bound when skipping missed occurrences


def _reminder_keyboard(reminder_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Done", callback_data=f"rem:done:{reminder_id}"),
        InlineKeyboardButton("💤 10 min", callback_data=f"rem:snooze:{reminder_id}"),
        InlineKeyboardButton("📅 Tomorrow", callback_data=f"rem:tomorrow:{reminder_id}"),
    ]])


def start_scheduler(application: Application) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()

    async def check_reminders():
        now = datetime.now(UTC)
        for reminder in db.due_reminders():
            telegram_id = reminder["users"]["telegram_id"]
            try:
                await application.bot.send_message(
                    chat_id=telegram_id,
                    text=f"⏰ {reminder['message']}",
                    reply_markup=_reminder_keyboard(reminder["id"]),
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to send reminder %s: %s", reminder["id"], exc)
                continue

            next_time = next_occurrence(
                datetime.fromisoformat(reminder["remind_at"]), reminder["recurring"]
            )
            if next_time is not None:
                # Skip occurrences missed during downtime instead of
                # rapid-firing one per minute until caught up.
                steps = 0
                while next_time <= now and steps < _CATCHUP_CAP:
                    next_time = next_occurrence(next_time, reminder["recurring"])
                    steps += 1
                db.reschedule_reminder(reminder["id"], next_time)
            else:
                db.mark_reminder_sent(reminder["id"])

    scheduler.add_job(check_reminders, "interval", seconds=60, id="reminder_check")
    scheduler.add_job(morning_routine, CronTrigger(minute="*"), args=[application], id="morning_check")
    scheduler.add_job(noon_sweep, CronTrigger(minute="*"), args=[application], id="noon_check")
    scheduler.add_job(evening_sweep, CronTrigger(minute="*"), args=[application], id="evening_check")
    scheduler.add_job(weekly_digest_sweep, CronTrigger(minute="*"), args=[application], id="weekly_digest")
    scheduler.start()
    return scheduler
