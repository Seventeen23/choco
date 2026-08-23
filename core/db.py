from datetime import UTC, datetime

from supabase import Client, create_client

from core.config import SUPABASE_KEY, SUPABASE_URL

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


# ---------- users ----------
def get_or_create_user(telegram_id: int, name: str | None) -> dict:
    res = supabase.table("users").select("*").eq("telegram_id", telegram_id).execute()
    if res.data:
        return res.data[0]
    res = supabase.table("users").insert({"telegram_id": telegram_id, "name": name}).execute()
    return res.data[0]


def set_timezone(user_id: int, timezone_name: str) -> bool:
    res = (
        supabase.table("users")
        .update({"timezone": timezone_name})
        .eq("id", user_id)
        .execute()
    )
    return bool(res.data)


def set_city(user_id: int, city: str) -> bool:
    res = supabase.table("users").update({"city": city}).eq("id", user_id).execute()
    return bool(res.data)


def all_users() -> list[dict]:
    return supabase.table("users").select("*").execute().data


def set_last_morning(user_id: int, local_date: str) -> bool:
    res = (
        supabase.table("users")
        .update({"last_morning": local_date})
        .eq("id", user_id)
        .execute()
    )
    return bool(res.data)


_STAMP_COLUMNS = {"last_morning", "last_noon", "last_evening", "last_weekly_digest"}


def set_daily_stamp(user_id: int, column: str, local_date: str) -> bool:
    """Stamp a daily/weekly push marker column on the user row."""
    if column not in _STAMP_COLUMNS:
        raise ValueError(f"unknown stamp column: {column!r}")
    res = supabase.table("users").update({column: local_date}).eq("id", user_id).execute()
    return bool(res.data)


# ---------- todos ----------
def add_todo(user_id: int, title: str) -> dict:
    return supabase.table("todos").insert({"user_id": user_id, "title": title}).execute().data[0]


def list_todos(user_id: int, include_done: bool = False) -> list[dict]:
    q = supabase.table("todos").select("*").eq("user_id", user_id)
    if not include_done:
        q = q.eq("is_done", False)
    return q.order("created_at", desc=False).execute().data


def todo_count(user_id: int) -> int:
    res = (
        supabase.table("todos")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .eq("is_done", False)
        .execute()
    )
    return res.count or 0


def complete_todo(user_id: int, todo_id: int) -> bool:
    res = (
        supabase.table("todos")
        .update({"is_done": True, "completed_at": datetime.now(UTC).isoformat()})
        .eq("user_id", user_id)
        .eq("id", todo_id)
        .execute()
    )
    return bool(res.data)


def todos_completed_since(user_id: int, since: datetime) -> list[dict]:
    return (
        supabase.table("todos")
        .select("id, title, completed_at")
        .eq("user_id", user_id)
        .eq("is_done", True)
        .gte("completed_at", since.isoformat())
        .execute()
        .data
    )


def delete_todo(user_id: int, todo_id: int) -> bool:
    res = supabase.table("todos").delete().eq("user_id", user_id).eq("id", todo_id).execute()
    return bool(res.data)


def delete_all_todos(user_id: int) -> int:
    res = supabase.table("todos").delete().eq("user_id", user_id).execute()
    return len(res.data)


# ---------- expenses ----------
def add_expense(user_id: int, amount: float, category: str, note: str | None) -> dict:
    return (
        supabase.table("expenses")
        .insert({"user_id": user_id, "amount": amount, "category": category, "note": note})
        .execute()
        .data[0]
    )


def expense_summary(user_id: int, since: datetime) -> list[dict]:
    return (
        supabase.table("expenses")
        .select("*")
        .eq("user_id", user_id)
        .gte("created_at", since.isoformat())
        .execute()
        .data
    )


# ---------- reminders ----------
def add_reminder(user_id: int, message: str, remind_at: datetime, recurring: str | None = None) -> dict:
    return (
        supabase.table("reminders")
        .insert(
            {
                "user_id": user_id,
                "message": message,
                "remind_at": remind_at.isoformat(),
                "recurring": recurring,
            }
        )
        .execute()
        .data[0]
    )


def due_reminders() -> list[dict]:
    now = datetime.now(UTC).isoformat()
    return (
        supabase.table("reminders")
        .select("*, users(telegram_id)")
        .eq("is_sent", False)
        .lte("remind_at", now)
        .execute()
        .data
    )


def mark_reminder_sent(reminder_id: int):
    supabase.table("reminders").update({"is_sent": True}).eq("id", reminder_id).execute()


def reschedule_reminder(reminder_id: int, next_time: datetime):
    supabase.table("reminders").update(
        {"remind_at": next_time.isoformat(), "is_sent": False}
    ).eq("id", reminder_id).execute()


def list_reminders(user_id: int) -> list[dict]:
    return (
        supabase.table("reminders")
        .select("*")
        .eq("user_id", user_id)
        .eq("is_sent", False)
        .order("remind_at")
        .execute()
        .data
    )


def get_reminder_with_owner(reminder_id: int) -> dict | None:
    res = (
        supabase.table("reminders")
        .select("*, users(telegram_id)")
        .eq("id", reminder_id)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def delete_reminder(user_id: int, reminder_id: int) -> bool:
    res = (
        supabase.table("reminders")
        .delete()
        .eq("user_id", user_id)
        .eq("id", reminder_id)
        .execute()
    )
    return bool(res.data)


def delete_all_reminders(user_id: int) -> int:
    res = supabase.table("reminders").delete().eq("user_id", user_id).execute()
    return len(res.data)


def update_reminder(
    user_id: int,
    reminder_id: int,
    remind_at: datetime | None = None,
    message: str | None = None,
    recurring: str | None = None,
) -> bool:
    update = {}
    if remind_at is not None:
        update["remind_at"] = remind_at.isoformat()
    if message is not None:
        update["message"] = message
    if recurring is not None:
        update["recurring"] = recurring
    if not update:
        return False
    res = (
        supabase.table("reminders")
        .update(update)
        .eq("user_id", user_id)
        .eq("id", reminder_id)
        .execute()
    )
    return bool(res.data)


def add_todos(user_id: int, titles: list[str]) -> list[dict]:
    rows = [{"user_id": user_id, "title": title} for title in titles]
    return supabase.table("todos").insert(rows).execute().data


def update_todo(user_id: int, todo_id: int, title: str) -> bool:
    res = (
        supabase.table("todos")
        .update({"title": title})
        .eq("user_id", user_id)
        .eq("id", todo_id)
        .execute()
    )
    return bool(res.data)


def clear_done(user_id: int) -> int:
    res = (
        supabase.table("todos")
        .delete()
        .eq("user_id", user_id)
        .eq("is_done", True)
        .execute()
    )
    return len(res.data)


def latest_expenses(user_id: int, limit: int = 3) -> list[dict]:
    return (
        supabase.table("expenses")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )


def delete_expense(user_id: int, expense_id: int) -> dict | None:
    res = (
        supabase.table("expenses")
        .delete()
        .eq("user_id", user_id)
        .eq("id", expense_id)
        .execute()
    )
    return res.data[0] if res.data else None


def update_expense(
    user_id: int,
    expense_id: int,
    amount: float | None = None,
    category: str | None = None,
    note: str | None = None,
) -> dict | None:
    update = {}
    if amount is not None:
        update["amount"] = amount
    if category is not None:
        update["category"] = category
    if note is not None:
        update["note"] = note
    if not update:
        return None
    res = (
        supabase.table("expenses")
        .update(update)
        .eq("user_id", user_id)
        .eq("id", expense_id)
        .execute()
    )
    return res.data[0] if res.data else None


# ---------- memories (long-term facts) ----------
def add_memory(user_id: int, content: str) -> dict:
    return supabase.table("memories").insert({"user_id": user_id, "content": content}).execute().data[0]


def list_memories(user_id: int, limit: int = 50) -> list[dict]:
    return (
        supabase.table("memories")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )


def delete_memory(user_id: int, memory_id: int) -> bool:
    res = (
        supabase.table("memories")
        .delete()
        .eq("user_id", user_id)
        .eq("id", memory_id)
        .execute()
    )
    return bool(res.data)


# ---------- chat history ----------
def add_chat_message(user_id: int, role: str, content: str):
    supabase.table("chat_history").insert(
        {"user_id": user_id, "role": role, "content": content}
    ).execute()


def get_recent_chat(user_id: int, limit: int = 12) -> list[dict]:
    res = (
        supabase.table("chat_history")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )
    return list(reversed(res))
