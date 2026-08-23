from core import db


def add(user_id: int, title) -> dict:
    title = str(title or "").strip()
    if not title:
        raise ValueError("a todo title is required")
    return db.add_todo(user_id, title)


def add_many(user_id: int, titles) -> list[dict]:
    if isinstance(titles, str):
        titles = [titles]
    cleaned = [str(t).strip() for t in (titles or []) if str(t).strip()]
    if not cleaned:
        raise ValueError("at least one todo title is required")
    return db.add_todos(user_id, cleaned)


def rename(user_id: int, todo_id: int, title) -> bool:
    title = str(title or "").strip()
    if not title:
        raise ValueError("a new title is required")
    return db.update_todo(user_id, todo_id, title)


def complete(user_id: int, todo_id: int) -> bool:
    return db.complete_todo(user_id, todo_id)


def delete(user_id: int, todo_id: int) -> bool:
    return db.delete_todo(user_id, todo_id)


def delete_all(user_id: int) -> int:
    return db.delete_all_todos(user_id)


def clear_done(user_id: int) -> int:
    return db.clear_done(user_id)


def open_items(user_id: int) -> list[dict]:
    return db.list_todos(user_id)
