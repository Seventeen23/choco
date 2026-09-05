"""Desktop virtual pet state aggregation.

Pulls a user's todos, reminders, and spending into one compact snapshot the
desktop pet polls to derive its mood and hover summary. Derived purely from
existing tables — no new schema needed.
"""
from datetime import UTC, datetime

from core import db
from core.timeutil import parse_utc, user_tz


def _next_reminder(user_id: int, tz):
    for r in db.list_reminders(user_id):
        local = parse_utc(r["remind_at"]).astimezone(tz)
        if local >= datetime.now(tz):
            return {
                "message": r["message"],
                "when": local.strftime("%a %d %b, %I:%M %p"),
            }
    return None


def _today_spend(user_id: int, tz) -> float:
    now_local = datetime.now(tz)
    start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = db.expense_summary(user_id, start_local.astimezone(UTC))
    return round(sum(r["amount"] for r in rows), 2)


def _hour_of_day(tz) -> int:
    return datetime.now(tz).hour


def build_state(user: dict) -> dict:
    """Return the pet-state snapshot for a user.

    mood ∈ {'happy', 'alert', 'sleepy', 'busy', 'idle'} — chosen by a few
    simple rules over the live data below.
    """
    user_id = user["id"]
    tz = user_tz(user)

    open_todos = db.todo_count(user_id)
    next_reminder = _next_reminder(user_id, tz)
    spend = _today_spend(user_id, tz)
    hour = _hour_of_day(tz)

    mood = "idle"
    if open_todos == 0:
        mood = "happy"
    elif open_todos >= 5:
        mood = "busy"
    if next_reminder is not None:
        mood = "alert"
    if hour >= 1 and hour <= 5:
        mood = "sleepy"

    summary = (
        f"{open_todos} todo{'s' if open_todos != 1 else ''} left"
        + (f" · next reminder {next_reminder['when']}" if next_reminder else "")
        + f" · ${spend:.2f} today"
    )

    return {
        "mood": mood,
        "open_todos": open_todos,
        "next_reminder": next_reminder,
        "spend_today": spend,
        "hour": hour,
        "summary": summary,
    }
