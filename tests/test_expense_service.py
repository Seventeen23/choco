from datetime import UTC, datetime, timedelta

import pytest

from core.services import expenses, todos

# ---------- aggregation ----------

def test_aggregate_totals_and_sorting():
    rows = [
        {"amount": 5.0, "category": "food"},
        {"amount": 2.5, "category": "fun"},
        {"amount": 3.0, "category": "food"},
    ]
    total, cats = expenses.aggregate(rows)
    assert total == pytest.approx(10.5)
    assert cats == [("food", 8.0), ("fun", 2.5)]


def test_aggregate_empty():
    assert expenses.aggregate([]) == (0, [])


# ---------- periods (with frozen clock) ----------

@pytest.fixture()
def frozen_now(monkeypatch):
    fixed = datetime(2026, 8, 20, 15, 0, tzinfo=UTC)

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz is not None else fixed.replace(tzinfo=None)

    monkeypatch.setattr(expenses, "datetime", FakeDateTime)
    return fixed


def test_period_start_today(frozen_now):
    start = expenses.period_start("today", UTC)
    assert start == frozen_now.replace(hour=0, minute=0, second=0, microsecond=0)


def test_period_start_week(frozen_now):
    start = expenses.period_start("week", UTC)
    assert start == frozen_now - timedelta(days=7)


def test_period_start_month(frozen_now):
    start = expenses.period_start("month", UTC)
    assert start == frozen_now - timedelta(days=30)


def test_period_start_unknown_raises():
    with pytest.raises(ValueError):
        expenses.period_start("fortnight", UTC)


# ---------- validation ----------

def test_log_rejects_bad_amount():
    with pytest.raises(ValueError):
        expenses.log(1, "abc")
    with pytest.raises(ValueError):
        expenses.log(1, -5)
    with pytest.raises(ValueError):
        expenses.log(1, 0)


def test_edit_recent_rejects_out_of_window():
    with pytest.raises(ValueError):
        expenses.edit_recent(1, 4)
    with pytest.raises(ValueError):
        expenses.edit_recent(1, 0)
    with pytest.raises(ValueError):
        expenses.edit_recent(1, "two")


def test_todos_reject_blank_titles():
    with pytest.raises(ValueError):
        todos.add(1, "   ")
    with pytest.raises(ValueError):
        todos.add_many(1, ["", "  "])
    with pytest.raises(ValueError):
        todos.rename(1, 5, None)
