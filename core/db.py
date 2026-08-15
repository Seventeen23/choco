from datetime import datetime, timezone
from supabase import create_client, Client
from core.config import SUPABASE_URL, SUPABASE_KEY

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
        .update({"is_done": True})
        .eq("user_id", user_id)
        .eq("id", todo_id)
        .execute()
    )
    return bool(res.data)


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
    now = datetime.now(timezone.utc).isoformat()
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


def reschedule_daily(reminder_id: int, next_time: datetime):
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


def delete_reminder(user_id: int, reminder_id: int) -> bool:
    res = (
        supabase.table("reminders")
        .delete()
        .eq("user_id", user_id)
        .eq("id", reminder_id)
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
