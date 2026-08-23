"""Content builders for periodic pushes: noon/evening check-ins and weekly digest."""
from datetime import UTC, datetime, timedelta

from core import db
from core.services import expenses as expense_svc
from core.services import reminders as reminder_svc
from core.timeutil import parse_utc, user_tz


def _today_reminders(user_id: int, tz) -> list[dict]:
    today = datetime.now(tz).date()
    out = []
    for r in reminder_svc.upcoming(user_id):
        local = parse_utc(r["remind_at"]).astimezone(tz)
        if local.date() == today:
            out.append((local, r))
    return sorted(out)


def build_noon_summary(user: dict) -> str:
    """Short midday status: open tasks + what's left today."""
    tz = user_tz(user)
    todos = db.todo_count(user["id"])
    left = _today_reminders(user["id"], tz)

    lines = ["☀️ Midday check-in!"]
    if todos:
        lines.append(f"📋 {todos} open task(s) — still time to chip away.")
    else:
        lines.append("📋 No open tasks. Purrfect 🐾")
    if left:
        nxt = left[0]
        lines.append(f"⏰ Next up today: {nxt[1]['message']} at {nxt[0]:%I:%M %p}")
    else:
        lines.append("⏰ Nothing else scheduled today.")
    return "\n".join(lines)


def build_evening_summary(user: dict) -> str:
    """Evening review: unfinished tasks + tomorrow preview."""
    tz = user_tz(user)
    now_local = datetime.now(tz)
    open_items = db.list_todos(user["id"])
    left_today = [r for r in _today_reminders(user["id"], tz) if r[0] > now_local]

    lines = ["🌙 Evening wind-down!"]
    if open_items:
        lines.append(f"📋 {len(open_items)} task(s) still open:")
        lines.extend(f"  #{t['id']} {t['title']}" for t in open_items[:5])
        if len(open_items) > 5:
            lines.append(f"  …and {len(open_items) - 5} more")
    else:
        lines.append("📋 All done for today. 🎉")

    tomorrow = now_local.date() + timedelta(days=1)
    upcoming = []
    for r in reminder_svc.upcoming(user["id"]):
        local = parse_utc(r["remind_at"]).astimezone(tz)
        if local.date() == tomorrow:
            upcoming.append((local, r))
    if left_today:
        lines.append(f"⏰ Still today: {left_today[0][1]['message']} at {left_today[0][0]:%I:%M %p}")
    if upcoming:
        lines.append("🔭 Tomorrow:")
        lines.extend(f"  {local:%I:%M %p} — {r['message']}" for local, r in upcoming[:5])
    return "\n".join(lines)


def build_weekly_digest(user: dict) -> str:
    """Sunday digest: spending, completed tasks, coming-up reminders."""
    tz = user_tz(user)
    lines = ["📊 Your week with Choco:"]

    try:
        rows = expense_svc.summary_rows(user["id"], "week", tz)
    except ValueError:
        rows = []
    if rows:
        total, cats = expense_svc.aggregate(rows)
        top = ", ".join(f"{cat} {amt:.2f}" for cat, amt in cats[:3])
        lines.append(f"💰 Spent {total:.2f} this week (top: {top})")
    else:
        lines.append("💰 No expenses logged this week.")

    week_start = (datetime.now(tz) - timedelta(days=7)).astimezone(UTC)
    done = db.todos_completed_since(user["id"], week_start)
    if done:
        lines.append(f"✅ Completed {len(done)} task(s):")
        lines.extend(f"  {t['title']}" for t in done[:5])
        if len(done) > 5:
            lines.append(f"  …and {len(done) - 5} more")
    else:
        lines.append("✅ No tasks completed this week — next week's a fresh one!")

    horizon = datetime.now(UTC) + timedelta(days=7)
    soon = [r for r in reminder_svc.upcoming(user["id"])
            if parse_utc(r["remind_at"]) <= horizon]
    if soon:
        lines.append(f"⏰ {len(soon)} reminder(s) coming up this week.")
    else:
        lines.append("⏰ No reminders scheduled for the coming week.")

    lines.append("Thanks for hanging out with me this week 🐱💗")
    return "\n".join(lines)
