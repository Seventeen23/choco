from core import db

PROMPT_MEMORY_LIMIT = 30


def remember(user_id: int, content) -> dict:
    content = str(content or "").strip()
    if not content:
        raise ValueError("a fact is required")
    if len(content) > 500:
        raise ValueError("keep memories under 500 characters")
    return db.add_memory(user_id, content)


def recall(user_id: int, keyword: str | None = None) -> list[dict]:
    items = db.list_memories(user_id)
    kw = (keyword or "").strip().lower()
    if kw:
        items = [m for m in items if kw in m["content"].lower()]
    return items


def forget(user_id: int, memory_id) -> bool:
    try:
        memory_id = int(memory_id)
    except (KeyError, TypeError, ValueError):
        raise ValueError("memory id is required") from None
    return db.delete_memory(user_id, memory_id)


def prompt_block(user_id: int) -> str:
    """Facts injected into the system prompt, oldest first for reading order."""
    items = list(reversed(db.list_memories(user_id, PROMPT_MEMORY_LIMIT)))
    if not items:
        return ""
    lines = "\n".join(f"- {m['content']}" for m in items)
    return (
        "\n\nWHAT YOU REMEMBER ABOUT THE USER (long-term):\n"
        f"{lines}\n"
        "Weave these facts in naturally when relevant; never contradict them."
    )
