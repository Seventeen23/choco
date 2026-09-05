"""Desktop pet state: mood derivation and snapshot shape."""
from datetime import UTC, datetime, timedelta

import pytest

from core import db
from core.services import pet

USER = {"id": 7, "telegram_id": 42, "timezone": "UTC+8"}


def _rem(hours_ahead, msg="gym"):
    at = datetime.now(UTC) + timedelta(hours=hours_ahead)
    return {"id": 1, "message": msg, "remind_at": at.isoformat(), "recurring": None}


@pytest.fixture()
def fake_db(monkeypatch):
    store = {"todos": 0, "reminders": [], "expenses": []}
    monkeypatch.setattr(db, "todo_count", lambda uid: store["todos"])
    monkeypatch.setattr(db, "list_reminders", lambda uid: store["reminders"])
    monkeypatch.setattr(db, "expense_summary", lambda uid, since: store["expenses"])
    return store


def test_mood_happy_when_caught_up(fake_db):
    state = pet.build_state(USER)
    assert state["mood"] == "happy"
    assert state["open_todos"] == 0
    assert state["next_reminder"] is None


def test_mood_busy_with_many_todos(fake_db):
    fake_db["todos"] = 5
    state = pet.build_state(USER)
    assert state["mood"] == "busy"


def test_mood_alert_with_upcoming_reminder(fake_db):
    fake_db["reminders"] = [_rem(2)]
    state = pet.build_state(USER)
    assert state["mood"] == "alert"
    assert state["next_reminder"]["message"] == "gym"


def test_sleepy_in_early_hours(fake_db, monkeypatch):
    monkeypatch.setattr(pet, "_hour_of_day", lambda tz: 3)
    state = pet.build_state(USER)
    assert state["mood"] == "sleepy"


def test_spend_today_included(fake_db):
    fake_db["expenses"] = [
        {"amount": 10.0},
        {"amount": 2.5},
    ]
    state = pet.build_state(USER)
    assert state["spend_today"] == 12.5
    assert "$12.50 today" in state["summary"]


def test_summary_counts_todos(fake_db):
    fake_db["todos"] = 3
    state = pet.build_state(USER)
    assert "3 todos left" in state["summary"]
