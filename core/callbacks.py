"""Inline-button actions on fired reminders: Done / Snooze 10 min / Tomorrow."""
import logging
from datetime import UTC, datetime, timedelta

from telegram import Update
from telegram.ext import ContextTypes

from core import db
from core.services.reminders import next_occurrence

logger = logging.getLogger(__name__)

_SNOOZE = timedelta(minutes=10)
_CATCHUP_CAP = 3660


def register(application) -> None:
    from telegram.ext import CallbackQueryHandler
    application.add_handler(
        CallbackQueryHandler(reminder_action, pattern=r"^rem:(done|snooze|tomorrow):\d+$")
    )


async def reminder_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, action, rid_s = query.data.split(":")
    reminder_id = int(rid_s)

    reminder = db.get_reminder_with_owner(reminder_id)
    if reminder is None:
        await query.answer("This reminder no longer exists.")
        await query.edit_message_reply_markup(reply_markup=None)
        return
    if update.effective_user.id != reminder["users"]["telegram_id"]:
        await query.answer("Not your reminder. 🐾", show_alert=True)
        return

    now = datetime.now(UTC)
    remind_at = datetime.fromisoformat(reminder["remind_at"])
    recurring = reminder["recurring"]

    if action == "done":
        nxt = next_occurrence(remind_at, recurring)
        if nxt is not None:
            steps = 0
            while nxt <= now and steps < _CATCHUP_CAP:
                nxt = next_occurrence(nxt, recurring)
                steps += 1
            db.reschedule_reminder(reminder_id, nxt)
            status = "Done! See you next time ✅"
        else:
            db.mark_reminder_sent(reminder_id)
            status = "Done! ✅"
    elif action == "snooze":
        db.reschedule_reminder(reminder_id, max(remind_at, now) + _SNOOZE)
        status = "Snoozed for 10 minutes 💤"
    else:  # tomorrow
        base = max(remind_at, now)
        tomorrow = (base + timedelta(days=1)).replace(hour=base.hour)
        if tomorrow <= now:  # DST edge — nudge forward a day until strictly future
            tomorrow += timedelta(days=1)
        db.reschedule_reminder(reminder_id, tomorrow)
        status = "Moved to tomorrow 📅"

    try:
        await query.edit_message_text(text=f"{query.message.text}\n\n{status}")
    except Exception:  # message may be uneditable; at least clear the buttons
        await query.edit_message_reply_markup(reply_markup=None)
    await query.answer()
