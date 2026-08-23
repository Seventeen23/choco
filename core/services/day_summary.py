from datetime import datetime

from core import db
from core.timeutil import parse_utc, user_tz


def build_day_summary(user: dict, weather: str | None) -> list[str]:
    """Lines describing the user's day: weather, open tasks, today's reminders."""
    lines = []

    if weather:
        lines.append(f"🌤️ {weather}")

    todos = db.todo_count(user["id"])
    if todos:
        lines.append(f"📋 You have {todos} open task(s).")
    else:
        lines.append("📋 No open tasks. 🎉")

    tz = user_tz(user)
    today = datetime.now(tz).date()
    due_today = []
    for r in db.list_reminders(user["id"]):
        local = parse_utc(r["remind_at"]).astimezone(tz)
        if local.date() == today:
            due_today.append(f"#{r['id']} — {local:%I:%M %p} — {r['message']}")
    if due_today:
        lines.append("⏰ Reminders today:")
        lines.extend(f"  {d}" for d in due_today[:5])
    else:
        lines.append("⏰ No reminders today.")

    return lines
