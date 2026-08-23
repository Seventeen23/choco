"""Tool schemas exposed to the LLM and their implementations.

Implementations are thin: validation and persistence live in core.services,
so slash commands and tools share one code path. Handlers here only adapt
between loose LLM args and typed service calls, returning model-friendly strings.
"""
import asyncio
import json

from core.ai import webtools
from core.services import expenses as expense_svc
from core.services import memories as memory_svc
from core.services import reminders as reminder_svc
from core.services import todos as todo_svc
from core.services.day_summary import build_day_summary
from core.timeutil import parse_utc, user_tz, user_tz_name


def _fn(name: str, description: str, props: dict, required: list[str]) -> dict:
    properties = {}
    for key, value in props.items():
        prop = {"type": value["type"], "description": value["description"]}
        if "items" in value:
            prop["items"] = value["items"]
        properties[key] = prop
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


TOOLS = [
    _fn("list_todos", "List the user's open todos.", {}, []),
    _fn("list_reminders", "List the user's upcoming reminders with their local times.", {}, []),
    _fn("expense_summary", "Summarize the user's spending.", {
        "period": {"type": "string", "description": "today, week, or month"},
    }, ["period"]),
    _fn("day_summary", "Give today's summary: open todo count and reminders due today.", {}, []),
    _fn("add_todo", "Add a new todo for the user.", {
        "title": {"type": "string", "description": "The task text"},
    }, ["title"]),
    _fn("add_todos", "Add several new todos for the user at once.", {
        "titles": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of task texts",
        },
    }, ["titles"]),
    _fn("update_todo", "Rename a todo.", {
        "id": {"type": "integer", "description": "The todo id"},
        "title": {"type": "string", "description": "The new task text"},
    }, ["id", "title"]),
    _fn("complete_todo", "Mark a todo as done.", {
        "id": {"type": "integer", "description": "The todo id"},
    }, ["id"]),
    _fn("delete_todo", "Delete a todo.", {
        "id": {"type": "integer", "description": "The todo id"},
    }, ["id"]),
    _fn("delete_all_todos", "Delete all of the user's todos.", {}, []),
    _fn("clear_done", "Delete all of the user's completed todos.", {}, []),
    _fn("add_reminder", "Set a reminder in the user's local time. A bare time like '17:00' or '5pm' "
        "means a ONE-TIME reminder today (tomorrow if that time has already passed). Only use "
        "recurring phrasing when the user asks for repeats: 'every day 07:00' (daily), "
        "'every friday 20:00' (weekly), 'every month 09:00' (monthly), 'every 3 days 20:00'. "
        "One-time reminders can also take a date: 'YYYY-MM-DD HH:MM', 'aug 16 09:30', '8/16 09:30' "
        "(year defaults to current). If no time is given, defaults to 7:00 AM.", {
        "when": {
            "type": "string",
            "description": "When to remind, e.g. '18:30' (one-time today), 'every day 07:00', "
            "'every friday 20:00', or '2026-08-25 14:00'",
        },
        "message": {"type": "string", "description": "What to remind them about"},
    }, ["when", "message"]),
    _fn("update_reminder", "Change a reminder's time and/or message.", {
        "id": {"type": "integer", "description": "The reminder id"},
        "when": {"type": "string",
                 "description": "New time (same formats as add_reminder; a bare 'HH:MM' is one-time, "
                                "'every day/friday/month/N days' repeats)"},
        "message": {"type": "string", "description": "New reminder text"},
    }, ["id"]),
    _fn("query_reminders",
        "Find the user's reminders matching a local time (e.g. '2pm'), a date (YYYY-MM-DD), and/or a keyword.", {
        "time": {"type": "string", "description": "Local time like '14:00' or '2pm' (optional)"},
        "date": {"type": "string", "description": "Date like '2026-08-15' (optional)"},
        "keyword": {"type": "string", "description": "Word to match in the reminder text (optional)"},
    }, []),
    _fn("delete_reminder", "Delete a reminder.", {
        "id": {"type": "integer", "description": "The reminder id"},
    }, ["id"]),
    _fn("delete_all_reminders", "Delete all of the user's reminders.", {}, []),
    _fn("add_expense", "Log an expense.", {
        "amount": {"type": "number", "description": "Positive amount, e.g. 12.5"},
        "category": {"type": "string", "description": "Category like food, transport, fun"},
        "note": {"type": "string", "description": "Optional short note"},
    }, ["amount", "category"]),
    _fn("undo_expense", "Remove the user's most recent expense. Only the latest expense can be undone.", {}, []),
    _fn("edit_expense",
        "Edit one of the user's latest 3 expenses. 'which' is 1 = most recent, 2 = second most recent, "
        "3 = third most recent.", {
        "which": {"type": "integer", "description": "1, 2, or 3 (only the latest 3 expenses can be edited)"},
        "amount": {"type": "number", "description": "New amount (optional)"},
        "category": {"type": "string", "description": "New category (optional)"},
        "note": {"type": "string", "description": "New note (optional)"},
    }, ["which"]),
    _fn("remember_fact", "Save a lasting fact or preference about the user (e.g. 'is vegetarian', "
        "'gym every friday', 'birthday is March 5'). Use whenever they share something worth remembering.", {
        "fact": {"type": "string", "description": "The fact to remember"},
    }, ["fact"]),
    _fn("recall_facts", "Look up saved facts about the user. Optionally filter by keyword.", {
        "keyword": {"type": "string", "description": "Optional word to filter by"},
    }, []),
    _fn("forget_fact", "Delete a previously saved fact by its id.", {
        "memory_id": {"type": "integer", "description": "The memory id from recall_facts"},
    }, ["memory_id"]),
    _fn("web_search", "Search the web and return top results with links and snippets. "
        "Use for current events, facts you're unsure about, or anything outside the user's data.", {
        "query": {"type": "string", "description": "The search query"},
    }, ["query"]),
    _fn("fetch_url", "Fetch a web page by URL and return its readable text. "
        "Use after a web search to read a promising result, or when the user shares a link.", {
        "url": {"type": "string", "description": "The full http(s) URL to fetch"},
    }, ["url"]),
]


# ---------- tool result formatters ----------

def _fmt_todos(user: dict) -> str:
    items = todo_svc.open_items(user["id"])
    if not items:
        return "No open todos."
    return json.dumps([{"id": t["id"], "title": t["title"]} for t in items])


def _fmt_reminders(user: dict) -> str:
    items = reminder_svc.upcoming(user["id"])
    if not items:
        return "No upcoming reminders."
    tz = user_tz(user)
    lines = []
    for r in items:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        suffix = reminder_svc.recurring_label(r["recurring"])
        lines.append(f"#{r['id']} {local:%Y-%m-%d %I:%M %p} {r['message']}{suffix}")
    return "\n".join(lines)


def _fmt_matched_reminders(user: dict, matches: list[dict]) -> str:
    tz = user_tz(user)
    lines = []
    for r in matches:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        suffix = reminder_svc.recurring_label(r["recurring"])
        lines.append(f"#{r['id']} — {local:%Y-%m-%d %I:%M %p} — {r['message']}{suffix}")
    return "\n".join(lines)


def _expense_summary(user: dict, period: str) -> str:
    try:
        rows = expense_svc.summary_rows(user["id"], period, user_tz(user))
    except ValueError:
        rows = None
    if rows is None:
        return f"Error: unknown period '{period}'. Use today, week, or month."
    if not rows:
        return f"No expenses for {period}."
    total, cats = expense_svc.aggregate(rows)
    cat_text = ", ".join(f"{cat}: {amt:.2f}" for cat, amt in cats)
    return f"Total {total:.2f}. By category: {cat_text}"


# ---------- tool implementations ----------

def _day_summary_tool(user: dict, args: dict) -> str:
    return "\n".join(build_day_summary(user, None))


def _add_todo(user: dict, args: dict) -> str:
    try:
        item = todo_svc.add(user["id"], args.get("title"))
    except ValueError as exc:
        return f"Error: {exc}"
    return f"Added task #{item['id']}: {item['title']}"


def _add_todos(user: dict, args: dict) -> str:
    try:
        rows = todo_svc.add_many(user["id"], args.get("titles") or [])
    except ValueError as exc:
        return f"Error: {exc}"
    names = ", ".join(t["title"] for t in rows)
    return f"Added {len(rows)} task(s): {names}"


def _todo_id(args: dict) -> int | None:
    try:
        return int(args["id"])
    except (KeyError, TypeError, ValueError):
        return None


def _update_todo(user: dict, args: dict) -> str:
    todo_id = _todo_id(args)
    if todo_id is None:
        return "Error: todo id is required."
    try:
        ok = todo_svc.rename(user["id"], todo_id, args.get("title"))
    except ValueError as exc:
        return f"Error: {exc}"
    return "Updated ✅" if ok else "Todo not found."


def _complete_todo(user: dict, args: dict) -> str:
    todo_id = _todo_id(args)
    if todo_id is None:
        return "Error: todo id is required."
    ok = todo_svc.complete(user["id"], todo_id)
    return "Marked done ✅" if ok else "Todo not found."


def _delete_todo(user: dict, args: dict) -> str:
    todo_id = _todo_id(args)
    if todo_id is None:
        return "Error: todo id is required."
    ok = todo_svc.delete(user["id"], todo_id)
    return "Deleted 🗑️" if ok else "Todo not found."


def _delete_all_todos(user: dict, args: dict) -> str:
    count = todo_svc.delete_all(user["id"])
    return f"Deleted {count} todo(s). 🗑️"


def _clear_done(user: dict, args: dict) -> str:
    count = todo_svc.clear_done(user["id"])
    return f"Deleted {count} completed todo(s). 🗑️"


def _add_reminder(user: dict, args: dict) -> str:
    when = str(args.get("when") or "").strip()
    message = str(args.get("message") or "").strip()
    tz = user_tz(user)
    try:
        run_utc, recurring = reminder_svc.set_from_spec(
            user["id"], when, message, tz, default_daily=False
        )
    except ValueError as exc:
        return f"Error: {exc}"
    return reminder_svc.reminder_set_text(run_utc, recurring, tz, user_tz_name(user), message)


def _update_reminder(user: dict, args: dict) -> str:
    reminder_id = _todo_id(args)  # same integer-arg shape
    if reminder_id is None:
        return "Error: reminder id is required."
    when = str(args.get("when") or "").strip()
    message = str(args.get("message") or "").strip()
    try:
        ok = reminder_svc.update_from_spec(
            user["id"], reminder_id, when, message, user_tz(user), default_daily=False
        )
    except ValueError as exc:
        return f"Error: {exc}"
    return "Updated reminder ✅" if ok else "Reminder not found."


def _query_reminders(user: dict, args: dict) -> str:
    matches = reminder_svc.query(
        user["id"],
        user_tz(user),
        time_spec=str((args or {}).get("time") or ""),
        date_spec=str((args or {}).get("date") or ""),
        keyword=str((args or {}).get("keyword") or ""),
    )
    if matches is None:
        return _fmt_reminders(user)
    if not matches:
        return "No reminders match that."
    return _fmt_matched_reminders(user, matches)


def _delete_reminder(user: dict, args: dict) -> str:
    reminder_id = _todo_id(args)  # same integer-arg shape
    if reminder_id is None:
        return "Error: reminder id is required."
    ok = reminder_svc.cancel(user["id"], reminder_id)
    return "Cancelled ❌" if ok else "Reminder not found."


def _delete_all_reminders(user: dict, args: dict) -> str:
    count = reminder_svc.delete_all(user["id"])
    return f"Deleted {count} reminder(s). 🗑️"


def _add_expense(user: dict, args: dict) -> str:
    try:
        row = expense_svc.log(user["id"], args.get("amount"), args.get("category"), args.get("note"))
    except ValueError as exc:
        return f"Error: {exc}"
    return f"Logged {row['amount']:.2f} under '{row['category']}'"


def _undo_expense(user: dict, args: dict) -> str:
    row = expense_svc.undo_latest(user["id"])
    if row is None:
        return "No expenses to undo."
    return f"Undone: removed {row['amount']:.2f} under '{row['category']}'"


def _edit_expense(user: dict, args: dict) -> str:
    try:
        result = expense_svc.edit_recent(
            user["id"],
            args.get("which"),
            amount=args.get("amount"),
            category=args.get("category"),
            note=args.get("note"),
        )
    except ValueError as exc:
        return f"Error: {exc}"
    if result is None:
        return "Expense not found."
    before, after = result
    return (
        f"Updated expense: {before['amount']:.2f} '{before['category']}' → "
        f"{after['amount']:.2f} '{after['category']}'"
    )


def _remember_fact(user: dict, args: dict) -> str:
    try:
        row = memory_svc.remember(user["id"], args.get("fact"))
    except ValueError as exc:
        return f"Error: {exc}"
    return f"Noted 🐾 (memory #{row['id']})"


def _recall_facts(user: dict, args: dict) -> str:
    items = memory_svc.recall(user["id"], keyword=str((args or {}).get("keyword") or ""))
    if not items:
        return "No saved facts match."
    return json.dumps([{"id": m["id"], "content": m["content"]} for m in items])


def _forget_fact(user: dict, args: dict) -> str:
    try:
        ok = memory_svc.forget(user["id"], (args or {}).get("memory_id"))
    except ValueError as exc:
        return f"Error: {exc}"
    return "Forgotten 🗑️" if ok else "Memory not found."


def _web_search(user: dict, args: dict) -> str:
    return webtools.web_search(str((args or {}).get("query") or ""))


def _fetch_url(user: dict, args: dict) -> str:
    return webtools.fetch_url(str((args or {}).get("url") or ""))


TOOL_HANDLERS = {
    "list_todos": lambda user, args: _fmt_todos(user),
    "list_reminders": lambda user, args: _fmt_reminders(user),
    "expense_summary": lambda user, args: _expense_summary(user, str((args or {}).get("period") or "today")),
    "day_summary": _day_summary_tool,
    "add_todo": _add_todo,
    "add_todos": _add_todos,
    "update_todo": _update_todo,
    "complete_todo": _complete_todo,
    "delete_todo": _delete_todo,
    "delete_all_todos": _delete_all_todos,
    "clear_done": _clear_done,
    "add_reminder": _add_reminder,
    "update_reminder": _update_reminder,
    "query_reminders": _query_reminders,
    "delete_reminder": _delete_reminder,
    "delete_all_reminders": _delete_all_reminders,
    "add_expense": _add_expense,
    "undo_expense": _undo_expense,
    "edit_expense": _edit_expense,
    "remember_fact": _remember_fact,
    "recall_facts": _recall_facts,
    "forget_fact": _forget_fact,
    "web_search": _web_search,
    "fetch_url": _fetch_url,
}


async def execute_tool_call(user: dict, tc) -> str:
    """Run a tool call off the event loop. DB-backed handlers are sync and run
    in a worker thread; web handlers do their I/O there too."""
    handler = TOOL_HANDLERS.get(tc.function.name)
    try:
        if handler is None:
            return f"Unknown tool: {tc.function.name}"
        args = json.loads(tc.function.arguments or "{}")
        if not isinstance(args, dict):
            args = {}
        return await asyncio.to_thread(handler, user, args)
    except Exception as exc:
        return f"Tool error: {exc}"
