"""AI tool handlers exercised end-to-end with a stubbed DB layer."""
import asyncio
import json

import pytest

from core import db
from core.ai.tools import TOOL_HANDLERS, execute_tool_call

USER = {"id": 1, "telegram_id": 42, "timezone": "UTC+8"}


class FakeTC:
    """Mimics the tool-call objects the OpenAI SDK returns."""

    def __init__(self, name, args=None):
        self.id = "call_1"
        self.function = type("F", (), {"name": name, "arguments": json.dumps(args or {})})()


@pytest.fixture()
def fake_db(monkeypatch):
    calls = []
    store = {"todos": [], "reminders": [], "expenses": []}

    monkeypatch.setattr(db, "add_todo", lambda uid, title: {"id": 1, "title": title})
    monkeypatch.setattr(db, "add_todos", lambda uid, titles: [{"id": i + 1, "title": t} for i, t in enumerate(titles)])
    monkeypatch.setattr(db, "list_todos", lambda uid, include_done=False: store["todos"])
    monkeypatch.setattr(db, "update_todo", lambda uid, tid, title: True)
    monkeypatch.setattr(db, "complete_todo", lambda uid, tid: True)
    monkeypatch.setattr(db, "delete_todo", lambda uid, tid: True)
    monkeypatch.setattr(db, "delete_all_todos", lambda uid: len(store["todos"]))
    monkeypatch.setattr(db, "clear_done", lambda uid: 2)

    monkeypatch.setattr(db, "list_reminders", lambda uid: store["reminders"])
    monkeypatch.setattr(
        db,
        "add_reminder",
        lambda uid, msg, at, recurring=None: calls.append(("add_reminder", msg)) or {"id": 9},
    )
    monkeypatch.setattr(db, "delete_reminder", lambda uid, rid: rid == 9)
    monkeypatch.setattr(db, "delete_all_reminders", lambda uid: len(store["reminders"]))

    monkeypatch.setattr(db, "expense_summary", lambda uid, since: store["expenses"])
    monkeypatch.setattr(db, "latest_expenses", lambda uid, n=3: list(reversed(store["expenses"]))[:n])
    monkeypatch.setattr(db, "delete_expense", lambda uid, eid: None)
    return calls


def call(name, args=None):
    return TOOL_HANDLERS[name](USER, args or {})


def test_add_and_list_todos(fake_db):
    assert call("add_todo", {"title": "Buy milk"}) == "Added task #1: Buy milk"
    assert "Error" in call("add_todo", {"title": "  "})


def test_add_todos_batch(fake_db):
    out = call("add_todos", {"titles": ["a", "b", "c"]})
    assert out == "Added 3 task(s): a, b, c"
    assert call("add_todos", {"titles": []}).startswith("Error")


def test_update_complete_delete_todo(fake_db):
    assert call("update_todo", {"id": 3, "title": "new"}) == "Updated ✅"
    assert call("complete_todo", {"id": 3}) == "Marked done ✅"
    assert call("delete_todo", {"id": 3}) == "Deleted 🗑️"
    assert call("delete_all_todos") == "Deleted 0 todo(s). 🗑️"
    assert call("clear_done") == "Deleted 2 completed todo(s). 🗑️"


def test_set_reminder_via_tool(fake_db):
    out = call("add_reminder", {"when": "every friday 20:00", "message": "gym"})
    assert "Weekly reminder set" in out
    assert fake_db and fake_db[0][0] == "add_reminder"


def test_add_reminder_bad_when(fake_db):
    assert call("add_reminder", {"when": "whenever", "message": "x"}).startswith("Error:")


def test_delete_reminder_paths(fake_db):
    assert call("delete_reminder", {"id": 9}) == "Cancelled ❌"
    assert call("delete_reminder", {"id": 10}) == "Reminder not found."


def test_expense_summary_empty(fake_db):
    assert call("expense_summary", {"period": "today"}) == "No expenses for today."


def test_undo_expense(monkeypatch):
    row = {"id": 7, "amount": 12.5, "category": "food"}
    monkeypatch.setattr(db, "latest_expenses", lambda uid, n=1: [row])
    assert call("undo_expense") == "Undone: removed 12.50 under 'food'"
    monkeypatch.setattr(db, "latest_expenses", lambda uid, n=1: [])
    assert call("undo_expense") == "No expenses to undo."


def test_execute_tool_call_unknown():
    tc = FakeTC("does_not_exist")
    assert asyncio.run(execute_tool_call(USER, tc)) == "Unknown tool: does_not_exist"


def test_execute_tool_call_bad_args():
    class BadTC:
        function = type("F", (), {"name": "list_todos", "arguments": "{not json"})()

    assert "Tool error" in asyncio.run(execute_tool_call(USER, BadTC()))
