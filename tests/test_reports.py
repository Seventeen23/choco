from datetime import UTC, datetime, timedelta

import pytest

from core import db
from core.services import memories, reports

USER = {"id": 7, "telegram_id": 42, "timezone": "UTC+8"}


@pytest.fixture()
def fake_db(monkeypatch):
    store = {"todos": [], "reminders": [], "done": [], "memories": [], "expenses": []}
    monkeypatch.setattr(db, "todo_count", lambda uid: len(store["todos"]))
    monkeypatch.setattr(db, "list_todos", lambda uid, include_done=False: store["todos"])
    monkeypatch.setattr(
        db,
        "list_reminders",
        lambda uid: store["reminders"],
    )
    monkeypatch.setattr(db, "todos_completed_since", lambda uid, since: store["done"])
    monkeypatch.setattr(db, "expense_summary", lambda uid, since: store["expenses"])
    monkeypatch.setattr(db, "list_memories", lambda uid, limit=50: list(store["memories"]))
    return store


def _rem(hours_ahead, msg):
    at = datetime.now(UTC) + timedelta(hours=hours_ahead)
    return {"id": len(msg), "message": msg, "remind_at": at.isoformat(), "recurring": None}


# ---------- noon ----------

def test_noon_summary_with_tasks(fake_db):
    fake_db["todos"] = [{"id": 1}, {"id": 2}]
    fake_db["reminders"] = [_rem(2, "gym"), _rem(6, "dinner")]
    out = reports.build_noon_summary(USER)
    assert "2 open task(s)" in out
    assert "gym" in out


def test_noon_summary_empty_day(fake_db):
    out = reports.build_noon_summary(USER)
    assert "No open tasks" in out
    assert "Nothing else scheduled today." in out


# ---------- evening ----------

def test_evening_lists_open_and_tomorrow(fake_db):
    fake_db["todos"] = [{"id": 1, "title": "buy milk"}]
    fake_db["reminders"] = [_rem(20, "dentist")]  # ~tomorrow
    out = reports.build_evening_summary(USER)
    assert "buy milk" in out
    assert "Tomorrow:" in out
    assert "dentist" in out


def test_evening_all_done(fake_db):
    out = reports.build_evening_summary(USER)
    assert "All done for today" in out


# ---------- weekly digest ----------

def test_digest_full(fake_db):
    fake_db["expenses"] = [
        {"amount": 10.0, "category": "food"},
        {"amount": 5.0, "category": "food"},
        {"amount": 2.0, "category": "fun"},
    ]
    fake_db["done"] = [{"title": "taxes"}, {"title": "laundry"}]
    fake_db["reminders"] = [_rem(48, "meeting")]
    out = reports.build_weekly_digest(USER)
    assert "Spent 17.00 this week" in out
    assert "food 15.00" in out
    assert "Completed 2 task(s)" in out
    assert "laundry" in out
    assert "coming up this week" in out


def test_digest_empty(fake_db):
    out = reports.build_weekly_digest(USER)
    assert "No expenses logged" in out
    assert "No tasks completed" in out
    assert "No reminders scheduled" in out


# ---------- memories service ----------

class MemDB:
    rows: dict = {}

    def reset(self):
        self.rows = {}


@pytest.fixture()
def mem_db(monkeypatch):
    data = {"rows": []}

    def add(uid, content):
        data["rows"].append({"id": len(data["rows"]) + 1, "content": content})
        return data["rows"][-1]

    def listing(uid, limit=50):
        return list(reversed(data["rows"]))[:limit]

    def delete(uid, mid):
        before = len(data["rows"])
        data["rows"] = [r for r in data["rows"] if r["id"] != mid]
        return len(data["rows"]) != before

    monkeypatch.setattr(db, "add_memory", add)
    monkeypatch.setattr(db, "list_memories", listing)
    monkeypatch.setattr(db, "delete_memory", delete)
    return data


def test_remember_rejects_blank(mem_db):
    with pytest.raises(ValueError):
        memories.remember(1, "   ")
    with pytest.raises(ValueError):
        memories.remember(1, "x" * 501)


def test_recall_filters_by_keyword(mem_db):
    memories.remember(1, "is vegetarian")
    memories.remember(1, "birthday March 5")
    hits = memories.recall(1, keyword="vegetarian")
    assert len(hits) == 1 and "vegetarian" in hits[0]["content"]
    assert memories.recall(1) == list(reversed(mem_db["rows"]))


def test_forget(mem_db):
    row = memories.remember(1, "temp fact")
    assert memories.forget(1, row["id"]) is True
    assert memories.forget(1, row["id"]) is False


def test_prompt_block_format(mem_db):
    assert memories.prompt_block(1) == ""
    memories.remember(1, "first")
    memories.remember(1, "second")
    block = memories.prompt_block(1)
    assert block.index("first") < block.index("second")  # oldest first
    assert "WHAT YOU REMEMBER" in block
