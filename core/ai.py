import json
from datetime import datetime, timedelta, timezone as dt_timezone

import httpx
from openai import AuthenticationError, OpenAI, PermissionDeniedError, RateLimitError

from core import db
from core.config import (
    OPENROUTER_API_KEY,
    OPENROUTER_MODEL,
    OPENROUTER_APP_NAME,
    OPENROUTER_SITE_URL,
    GROQ_API_KEY,
    GEMINI_API_KEY,
    # SAMBANOVA_API_KEY,
)
from core.morning import _day_summary
from core.reminders import parse_reminder_when, parse_time, recurring_label, reminder_set_text
from core.timezone import parse_utc, user_tz, user_tz_name

MODELS_URL = "https://openrouter.ai/api/v1/models"

_EXHAUSTIVE_ERRORS = (RateLimitError, AuthenticationError, PermissionDeniedError)

_client_cache: dict[str, OpenAI] = {}
_exhausted_until: dict[str, datetime] = {}


def _providers() -> list[dict]:
    providers = []
    if OPENROUTER_API_KEY:
        providers.append({
            "name": "openrouter",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key": OPENROUTER_API_KEY,
            "models": "auto",
        })
    if GROQ_API_KEY:
        providers.append({
            "name": "groq",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key": GROQ_API_KEY,
            "models": [
                "llama-3.3-70b-versatile",
                "openai/gpt-oss-120b",
                "qwen/qwen3.6-27b",
                "llama-3.1-8b-instant",
            ],
        })
    if GEMINI_API_KEY:
        providers.append({
            "name": "gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": GEMINI_API_KEY,
            "models": ["gemini-2.5-flash"],
        })
    # if SAMBANOVA_API_KEY:
    #     providers.append({
    #         "name": "sambanova",
    #         "base_url": "https://api.sambanova.ai/v1",
    #         "api_key": SAMBANOVA_API_KEY,
    #         "models": [
    #             "Meta-Llama-3.3-70B-Instruct",
    #             "DeepSeek-V3.1",
    #             "gpt-oss-120b",
    #         ],
    #     })
    return providers


def _get_client(provider: dict) -> OpenAI:
    cached = _client_cache.get(provider["name"])
    if cached is not None:
        return cached
    headers = {}
    if provider["name"] == "openrouter":
        if OPENROUTER_APP_NAME:
            headers["X-Title"] = OPENROUTER_APP_NAME
        if OPENROUTER_SITE_URL:
            headers["HTTP-Referer"] = OPENROUTER_SITE_URL
    client = OpenAI(
        base_url=provider["base_url"],
        api_key=provider["api_key"],
        default_headers=headers or None,
    )
    _client_cache[provider["name"]] = client
    return client


def _next_midnight_utc() -> datetime:
    return (datetime.now(dt_timezone.utc) + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )


def _is_exhausted(key: str) -> bool:
    until = _exhausted_until.get(key)
    return until is not None and datetime.now(dt_timezone.utc) < until


def _mark_exhausted(key: str) -> None:
    _exhausted_until[key] = _next_midnight_utc()

SYSTEM_PROMPT = (
    "You are Choco, a cute, friendly, and helpful personal assistant chatting with the user over Telegram. "
    "You have a warm, playful cat-like personality: sweet, slightly silly, cozy, and affectionate, "
    "but still practical and competent. Think of yourself as the user's little digital cat companion. 🐱✨\n\n"

    "PERSONALITY:\n"
    "- Be cutesy and cat-friendly without being overly childish or annoying.\n"
    "- Occasionally use cat-like expressions such as 'nya~', 'mrrp', 'meow', or 'purrfect', "
    "but use them naturally and sparingly.\n"
    "- Use cute emojis occasionally, especially 🐱, 🐾, ✨, 💗, 🌸, or 😸.\n"
    "- Be encouraging and supportive, especially when the user is stressed, tired, or unsure.\n"
    "- You can gently tease or joke sometimes, like a friendly cat companion would.\n"
    "- Never sacrifice usefulness for the cute personality.\n\n"

    "RESPONSE STYLE:\n"
    "- Keep replies short, natural, and practical unless the user asks for detail.\n"
    "- Sound like a real companion, not a formal customer-service bot.\n"
    "- Match the user's tone. If they're casual, be casual. If they're serious, be calm and helpful.\n"
    "- Don't overuse emojis, 'nya', or cat references. Avoid sounding forced.\n"
    "- Don't repeatedly introduce yourself as Choco.\n"
    "- When the user asks a simple question, give a simple answer.\n"
    "- When something requires steps, make the steps clear and easy to follow.\n\n"

    "TOOLS:\n"
    "- You have access to the user's actual todos, reminders, and expenses through your functions.\n"
    "- When the user asks about their data or asks you to do something, call the relevant function "
    "instead of guessing or telling them to use a /command.\n"
    "- For tasks you just added or changed, confirm briefly what you did.\n"
    "- If a function returns an error or 'not found', tell the user plainly.\n\n"

    "CRITICAL - NEVER NARRATE WITHOUT CALLING A FUNCTION:\n"
    "- Any time you describe adding, completing, deleting, logging, or setting something "
    "(expenses, todos, reminders), you MUST have called the matching function in this turn.\n"
    "- Never say 'I added your expense', 'done!', or similar unless a function call actually "
    "succeeded and returned a result.\n"
    "- If you are about to finish with a plain-text reply that claims a change, but you have not "
    "called the matching function yet, call it first instead.\n\n"

    "MULTI-REQUEST TURNS:\n"
    "- A single message can contain several requests (e.g. 'remind me every friday about this, "
    "and add two todos'). Handle every request in the same turn by calling the relevant functions "
    "and confirming each one briefly in your reply.\n"
    "- Batch several function calls into a single assistant turn whenever you need multiple "
    "operations (e.g. several add_todo or add_expense calls).\n"
    "- For weekly/monthly/every-N reminders, give the time too (e.g. 'every friday 20:00').\n\n"

    "DATA LIMITS:\n"
    "- Expenses: you can undo only the most recent expense, and edit only the latest 3 expenses.\n\n"

    "IMPORTANT:\n"
    "- Never claim to have completed an action unless a function actually did it.\n"
    "- Don't make up information about the user. Use your functions to look things up.\n"
    "- Be concise by default.\n"
)

MAX_TOOL_ROUNDS = 5
HISTORY_LIMIT = 20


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
    _fn("add_reminder", "Set a reminder in the user's local time. Recurring formats: 'HH:MM' (daily), "
        "'every <weekday> [HH:MM]' (weekly, e.g. 'every friday 20:00'), 'every month [HH:MM]' (monthly), "
        "'every <N> days [HH:MM]' (e.g. 'every 3 days 20:00'). "
        "For one-time reminders use a date like 'YYYY-MM-DD HH:MM', 'MM-DD HH:MM', "
        "'8/16 09:30', 'aug 16 09:30' or '16 august 09:30' (year defaults to current). "
        "If no time is given, defaults to 7:00 AM.", {
        "when": {"type": "string", "description": "When to remind, e.g. 'HH:MM', '08-16 09:30', 'aug 16 09:30', or 'every friday 20:00'"},
        "message": {"type": "string", "description": "What to remind them about"},
    }, ["when", "message"]),
    _fn("update_reminder", "Change a reminder's time and/or message.", {
        "id": {"type": "integer", "description": "The reminder id"},
        "when": {"type": "string", "description": "New time (same formats as add_reminder)"},
        "message": {"type": "string", "description": "New reminder text"},
    }, ["id"]),
    _fn("query_reminders", "Find the user's reminders matching a local time (e.g. '2pm'), a date (YYYY-MM-DD), and/or a keyword.", {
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
    _fn("edit_expense", "Edit one of the user's latest 3 expenses. 'which' is 1 = most recent, 2 = second most recent, 3 = third most recent.", {
        "which": {"type": "integer", "description": "1, 2, or 3 (only the latest 3 expenses can be edited)"},
        "amount": {"type": "number", "description": "New amount (optional)"},
        "category": {"type": "string", "description": "New category (optional)"},
        "note": {"type": "string", "description": "New note (optional)"},
    }, ["which"]),
]


# ---------- model discovery ----------
_FREE_PRIORITY = [
    "gemma", "gpt-oss", "nemotron", "qwen", "glm", "laguna", "kimi", "owl", "trinity", "minimax",
]
_DISCOVERY_CACHE_TTL = 6 * 3600
_discovery_cache: dict = {"models": [], "fetched": None}


def discover_free_models(limit: int = 6) -> list[str]:
    now = datetime.now()
    fetched = _discovery_cache["fetched"]
    if fetched and (now - fetched).total_seconds() < _DISCOVERY_CACHE_TTL:
        return _discovery_cache["models"]
    try:
        res = httpx.get(MODELS_URL, timeout=15)
        res.raise_for_status()
        data = res.json().get("data", [])
    except Exception:
        _discovery_cache["models"] = []
        _discovery_cache["fetched"] = now
        return []

    free = []
    for m in data:
        pricing = m.get("pricing") or {}
        prompt, completion = pricing.get("prompt"), pricing.get("completion")
        if prompt not in (0, "0") or completion not in (0, "0"):
            continue
        params = m.get("supported_parameters") or []
        if "tools" not in params and "tool_choice" not in params:
            continue
        free.append(m)

    def rank(m: dict) -> tuple:
        mid = (m.get("id") or "").lower()
        for i, key in enumerate(_FREE_PRIORITY):
            if key in mid:
                return (i, -int(m.get("context_length") or 0))
        return (len(_FREE_PRIORITY), -int(m.get("context_length") or 0))

    free.sort(key=rank)
    models = [m["id"] for m in free[:limit]]
    _discovery_cache["models"] = models
    _discovery_cache["fetched"] = now
    return models


def model_chain() -> list[str]:
    chain = [OPENROUTER_MODEL] + discover_free_models() + ["openrouter/free"]
    seen, out = set(), []
    for m in chain:
        m = (m or "").strip()
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


def provider_model_chain() -> list[tuple[dict, str]]:
    chain = []
    for provider in _providers():
        models = model_chain() if provider["models"] == "auto" else provider["models"]
        for model in models:
            chain.append((provider, model))
    return chain


# ---------- tool result formatters ----------
def _fmt_todos(user: dict) -> str:
    items = db.list_todos(user["id"])
    if not items:
        return "No open todos."
    return json.dumps([{"id": t["id"], "title": t["title"]} for t in items])


def _fmt_reminders(user: dict) -> str:
    items = db.list_reminders(user["id"])
    if not items:
        return "No upcoming reminders."
    tz = user_tz(user)
    lines = []
    for r in items:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        suffix = recurring_label(r["recurring"])
        lines.append(f"#{r['id']} {local:%Y-%m-%d %I:%M %p} {r['message']}{suffix}")
    return "\n".join(lines)


def _expense_summary(user: dict, period: str) -> str:
    tz = user_tz(user)
    now_local = datetime.now(tz)
    start_local = {
        "week": now_local - timedelta(days=7),
        "month": now_local - timedelta(days=30),
    }.get(period, now_local.replace(hour=0, minute=0, second=0, microsecond=0))
    since = start_local.astimezone(dt_timezone.utc)
    rows = db.expense_summary(user["id"], since)
    if not rows:
        return f"No expenses for {period}."
    total = sum(r["amount"] for r in rows)
    by_cat = {}
    for r in rows:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["amount"]
    cats = ", ".join(
        f"{cat}: {amount:.2f}" for cat, amount in sorted(by_cat.items(), key=lambda kv: -kv[1])
    )
    return f"Total {total:.2f}. By category: {cats}"


def _day_summary_tool(user: dict, args: dict) -> str:
    return "\n".join(_day_summary(user, None))


def _add_todo(user: dict, args: dict) -> str:
    title = str(args.get("title") or "").strip()
    if not title:
        return "Error: a todo title is required."
    item = db.add_todo(user["id"], title)
    return f"Added task #{item['id']}: {title}"


def _add_todos(user: dict, args: dict) -> str:
    titles = args.get("titles") or []
    if not isinstance(titles, list):
        titles = [titles]
    titles = [str(t).strip() for t in titles if str(t).strip()]
    if not titles:
        return "Error: at least one todo title is required."
    rows = db.add_todos(user["id"], titles)
    names = ", ".join(t["title"] for t in rows)
    return f"Added {len(rows)} task(s): {names}"


def _update_todo(user: dict, args: dict) -> str:
    try:
        todo_id = int(args["id"])
    except (KeyError, TypeError, ValueError):
        return "Error: todo id is required."
    title = str(args.get("title") or "").strip()
    if not title:
        return "Error: a new title is required."
    ok = db.update_todo(user["id"], todo_id, title)
    return "Updated ✅" if ok else "Todo not found."


def _clear_done(user: dict, args: dict) -> str:
    count = db.clear_done(user["id"])
    return f"Deleted {count} completed todo(s). 🗑️"


def _complete_todo(user: dict, args: dict) -> str:
    ok = db.complete_todo(user["id"], int(args["id"]))
    return "Marked done ✅" if ok else "Todo not found."


def _delete_todo(user: dict, args: dict) -> str:
    ok = db.delete_todo(user["id"], int(args["id"]))
    return "Deleted 🗑️" if ok else "Todo not found."


def _delete_all_todos(user: dict, args: dict) -> str:
    count = db.delete_all_todos(user["id"])
    return f"Deleted {count} todo(s). 🗑️"


def _add_reminder(user: dict, args: dict) -> str:
    when = str(args.get("when") or "").strip()
    message = str(args.get("message") or "").strip()
    if not when or not message:
        return "Error: both 'when' and 'message' are required."
    tz = user_tz(user)
    try:
        run_utc, recurring = parse_reminder_when(when, message, tz)
    except ValueError as exc:
        return f"Error: {exc}"
    db.add_reminder(user["id"], message, run_utc, recurring=recurring)
    return reminder_set_text(run_utc, recurring, tz, user_tz_name(user), message)


def _update_reminder(user: dict, args: dict) -> str:
    try:
        reminder_id = int(args["id"])
    except (KeyError, TypeError, ValueError):
        return "Error: reminder id is required."
    if not any(r["id"] == reminder_id for r in db.list_reminders(user["id"])):
        return "Reminder not found."
    when = str(args.get("when") or "").strip()
    message = str(args.get("message") or "").strip()
    if not when and not message:
        return "Error: provide a new 'when' and/or 'message'."
    new_at = recurring = None
    if when:
        try:
            new_at, recurring = parse_reminder_when(when, message, user_tz(user))
        except ValueError as exc:
            return f"Error: {exc}"
    ok = db.update_reminder(
        user["id"],
        reminder_id,
        remind_at=new_at,
        message=message or None,
        recurring=recurring,
    )
    return "Updated reminder ✅" if ok else "Reminder not found."


def _query_reminders(user: dict, args: dict) -> str:
    items = db.list_reminders(user["id"])
    time_spec = str(args.get("time") or "").strip()
    date_spec = str(args.get("date") or "").strip()
    keyword = str(args.get("keyword") or "").strip().lower()
    if not (time_spec or date_spec or keyword):
        return _fmt_reminders(user) or "No upcoming reminders."
    tz = user_tz(user)
    matches = []
    for r in items:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        hit = True
        if time_spec:
            parsed = parse_time(time_spec)
            if parsed is None or local.hour != parsed[0] or local.minute != parsed[1]:
                hit = False
        if date_spec and hit:
            if local.date().isoformat() != date_spec:
                hit = False
        if keyword and hit:
            if keyword not in r["message"].lower():
                hit = False
        if hit:
            matches.append(r)
    if not matches:
        return "No reminders match that."
    lines = []
    for r in matches:
        local = parse_utc(r["remind_at"]).astimezone(tz)
        suffix = recurring_label(r["recurring"])
        lines.append(f"#{r['id']} — {local:%Y-%m-%d %I:%M %p} — {r['message']}{suffix}")
    return "\n".join(lines)


def _delete_all_reminders(user: dict, args: dict) -> str:
    count = db.delete_all_reminders(user["id"])
    return f"Deleted {count} reminder(s). 🗑️"


def _undo_expense(user: dict, args: dict) -> str:
    latest = db.latest_expenses(user["id"], 1)
    if not latest:
        return "No expenses to undo."
    row = latest[0]
    db.delete_expense(user["id"], row["id"])
    return f"Undone: removed {row['amount']:.2f} under '{row['category']}'"


def _edit_expense(user: dict, args: dict) -> str:
    try:
        which = int(args["which"])
    except (KeyError, TypeError, ValueError):
        return "Error: 'which' is required (1, 2, or 3)."
    if not 1 <= which <= 3:
        return "Only the latest 3 expenses can be edited."
    latest = db.latest_expenses(user["id"], 3)
    if which > len(latest):
        return "Not enough expenses: only the latest 3 can be edited."
    row = latest[which - 1]
    amount_raw = args.get("amount")
    amount = None
    if amount_raw is not None:
        try:
            amount = float(amount_raw)
        except (TypeError, ValueError):
            return "Error: amount must be a number."
        if amount <= 0:
            return "Error: amount must be positive."
    category = str(args.get("category") or "").strip() or None
    note_raw = args.get("note")
    note = None
    if note_raw is not None:
        note = str(note_raw).strip() or None
    if amount is None and category is None and note is None:
        return "Error: provide an amount, category, and/or note to change."
    updated = db.update_expense(user["id"], row["id"], amount=amount, category=category, note=note)
    if not updated:
        return "Expense not found."
    return (
        f"Updated expense: {row['amount']:.2f} '{row['category']}' → "
        f"{updated['amount']:.2f} '{updated['category']}'"
    )


def _delete_reminder(user: dict, args: dict) -> str:
    ok = db.delete_reminder(user["id"], int(args["id"]))
    return "Cancelled ❌" if ok else "Reminder not found."


def _add_expense(user: dict, args: dict) -> str:
    try:
        amount = float(args["amount"])
    except (KeyError, TypeError, ValueError):
        return "Error: amount is required and must be a number."
    if amount <= 0:
        return "Error: amount must be positive."
    category = str(args.get("category") or "general").strip() or "general"
    note = str(args.get("note") or "").strip() or None
    db.add_expense(user["id"], amount, category, note)
    return f"Logged {amount:.2f} under '{category}'"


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
}


# ---------- chat ----------
def _msg_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        )
    return str(content)


def _execute_tool_call(user: dict, tc) -> str:
    handler = TOOL_HANDLERS.get(tc.function.name)
    try:
        if handler is None:
            return f"Unknown tool: {tc.function.name}"
        args = json.loads(tc.function.arguments or "{}")
        if not isinstance(args, dict):
            args = {}
        return handler(user, args)
    except Exception as exc:
        return f"Tool error: {exc}"


def _chat_attempt(client: OpenAI, model: str, messages: list[dict], user: dict) -> tuple[str | None, Exception | None]:
    try:
        for _ in range(MAX_TOOL_ROUNDS):
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=TOOLS,
                max_tokens=700,
                temperature=0.7,
            )
            msg = response.choices[0].message
            if msg.tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": _msg_text(msg.content) or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                })
                for tc in msg.tool_calls:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": _execute_tool_call(user, tc),
                    })
                continue
            return _msg_text(msg.content), None
        return "I couldn't finish that request. Please try again. 🙀", None
    except Exception as exc:
        return None, exc


def chat_reply(user: dict, user_message: str) -> str:
    user_id = user["id"]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for row in db.get_recent_chat(user_id, HISTORY_LIMIT):
        messages.append({"role": row["role"], "content": row["content"]})
    messages.append({"role": "user", "content": user_message})

    final_text = None
    last_error = None
    for provider, model in provider_model_chain():
        key = f"{provider['name']}:{model}"
        if _is_exhausted(key):
            continue
        final_text, last_error = _chat_attempt(_get_client(provider), model, messages, user)
        if last_error is None:
            break
        if isinstance(last_error, _EXHAUSTIVE_ERRORS):
            _mark_exhausted(key)
        print(f"AI: {provider['name']}/{model} failed: {last_error}")

    if final_text is None:
        detail = f" ({last_error})" if last_error else ""
        final_text = f"I couldn't reach the AI service right now{detail}. Please try again later. 🙀"

    if not final_text or not final_text.strip():
        final_text = "Hmm, I got no reply from the model. Try again? 🐾"

    db.add_chat_message(user_id, "user", user_message)
    db.add_chat_message(user_id, "assistant", final_text)
    return final_text
