"""Tests for async tool execution and reminder button callbacks."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from core import callbacks, db
from core.ai import tools

# ---------- execute_tool_call ----------

def test_execute_unknown_tool():
    tc = SimpleNamespace(function=SimpleNamespace(name="nope", arguments="{}"))

    async def run():
        return await tools.execute_tool_call({"id": 1}, tc)

    assert "Unknown tool" in asyncio.run(run())


def test_execute_bad_arguments():
    tc = SimpleNamespace(function=SimpleNamespace(name="add_todo", arguments="not json"))

    async def run():
        return await tools.execute_tool_call({"id": 1}, tc)

    assert "Tool error" in asyncio.run(run())


def test_execute_routes_through_handler(monkeypatch):
    monkeypatch.setattr(
        tools.todo_svc, "add", lambda uid, title: {"id": 5, "title": title}
    )
    tc = SimpleNamespace(
        function=SimpleNamespace(name="add_todo", arguments='{"title": "hi"}')
    )

    async def run():
        return await tools.execute_tool_call({"id": 1}, tc)

    assert "Added task #5: hi" == asyncio.run(run())


# ---------- callback helpers ----------

class FakeQuery:
    def __init__(self, data, message_text="⏰ gym"):
        self.data = data
        self.message = SimpleNamespace(text=message_text)
        self.answered_with = None
        self.edited_text = None
        self.markup_cleared = False
        self.alert = None

    async def answer(self, text=None, show_alert=False):
        self.answered_with = text
        if show_alert:
            self.alert = text

    async def edit_message_text(self, text, **kwargs):
        self.edited_text = text

    async def edit_message_reply_markup(self, **kwargs):
        self.markup_cleared = True


def _reminder(rid, owner_tid, remind_at, recurring=None):
    return {
        "id": rid,
        "user_id": 1,
        "message": "gym",
        "remind_at": remind_at.isoformat(),
        "recurring": recurring,
        "is_sent": False,
        "users": {"telegram_id": owner_tid},
    }


@pytest.fixture
def store(monkeypatch):
    rem = _reminder(7, 111, datetime.now(UTC) + timedelta(hours=2))
    saved = {}

    fake_db = {
        "get_reminder_with_owner": lambda rid: rem,
        "mark_reminder_sent": lambda rid: saved.setdefault("sent", rid),
        "reschedule_reminder": lambda rid, at: saved.update({"rescheduled": (rid, at)}),
    }
    for name, fn in fake_db.items():
        monkeypatch.setattr(db, name, fn)
    return saved


def _update_for(tid, query):
    return SimpleNamespace(callback_query=query, effective_user=SimpleNamespace(id=tid))


def test_done_marks_one_time_sent(store):
    query = FakeQuery("rem:done:7")
    asyncio.run(callbacks.reminder_action(_update_for(111, query), None))
    assert store.get("sent") == 7
    assert "Done" in query.edited_text


def test_done_recurring_reschedules_forward(store, monkeypatch):
    rem = _reminder(7, 111, datetime.now(UTC) + timedelta(days=-30), recurring="daily")
    monkeypatch.setattr(db, "get_reminder_with_owner", lambda rid: rem)
    query = FakeQuery("rem:done:7")
    asyncio.run(callbacks.reminder_action(_update_for(111, query), None))
    rid, at = store["rescheduled"]
    assert rid == 7 and at > datetime.now(UTC)


def test_snooze_and_tomorrow_reschedule(store, monkeypatch):
    # snooze: overdue reminder fires again ~10 minutes out
    overdue = _reminder(7, 111, datetime.now(UTC) - timedelta(hours=1))
    monkeypatch.setattr(db, "get_reminder_with_owner", lambda rid: overdue)
    asyncio.run(callbacks.reminder_action(_update_for(111, FakeQuery("rem:snooze:7")), None))
    rid, at = store["rescheduled"]
    delta = at - datetime.now(UTC)
    assert rid == 7 and timedelta(minutes=9) < delta < timedelta(minutes=11)

    # tomorrow: same clock time next day
    asyncio.run(callbacks.reminder_action(_update_for(111, FakeQuery("rem:tomorrow:7")), None))
    rid, at = store["rescheduled"]
    assert at > datetime.now(UTC) + timedelta(hours=23)


def test_wrong_user_is_rejected(store):
    query = FakeQuery("rem:done:7")
    asyncio.run(callbacks.reminder_action(_update_for(999, query), None))
    assert query.alert is not None  # told off via alert
    assert "sent" not in store


def test_missing_reminder_clears_buttons(store, monkeypatch):
    monkeypatch.setattr(db, "get_reminder_with_owner", lambda rid: None)
    query = FakeQuery("rem:done:7")
    asyncio.run(callbacks.reminder_action(_update_for(111, query), None))
    assert query.markup_cleared
