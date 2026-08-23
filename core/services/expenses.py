from datetime import UTC, datetime, timedelta

from core import db

PERIODS = ("today", "week", "month")


def period_start(period: str, tz) -> datetime:
    """UTC start of an expense period ('today' | 'week' | 'month')."""
    now_local = datetime.now(tz)
    start_local = {
        "today": now_local.replace(hour=0, minute=0, second=0, microsecond=0),
        "week": now_local - timedelta(days=7),
        "month": now_local - timedelta(days=30),
    }.get(period)
    if start_local is None:
        raise ValueError(f"unknown period: {period!r}")
    return start_local.astimezone(UTC)


def aggregate(rows: list[dict]) -> tuple[float, list[tuple[str, float]]]:
    """Total and per-category totals (sorted high->low) for expense rows."""
    total = sum(r["amount"] for r in rows)
    by_cat: dict[str, float] = {}
    for r in rows:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["amount"]
    return total, sorted(by_cat.items(), key=lambda kv: -kv[1])


def summary_rows(user_id: int, period: str, tz) -> list[dict]:
    since = period_start(period, tz)
    return db.expense_summary(user_id, since)


def log(user_id: int, amount, category: str | None = None, note: str | None = None) -> dict:
    """Validate + persist an expense. Raises ValueError on bad input."""
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        raise ValueError("amount must be a number") from None
    if amount <= 0:
        raise ValueError("amount must be positive")
    category = (category or "general").strip() or "general"
    note = (note or "").strip() or None
    return db.add_expense(user_id, amount, category, note)


def undo_latest(user_id: int) -> dict | None:
    """Remove the most recent expense; returns the deleted row or None."""
    latest = db.latest_expenses(user_id, 1)
    if not latest:
        return None
    row = latest[0]
    db.delete_expense(user_id, row["id"])
    return row


EDIT_WINDOW = 3


def edit_recent(
    user_id: int,
    which,
    amount=None,
    category=None,
    note=None,
) -> tuple[dict, dict] | None:
    """Edit one of the latest EDIT_WINDOW expenses (1 = most recent).

    Returns (row_before, row_after) or None if not found. Raises ValueError on bad input."""
    try:
        which = int(which)
    except (KeyError, TypeError, ValueError):
        raise ValueError("'which' must be 1, 2, or 3") from None
    if not 1 <= which <= EDIT_WINDOW:
        raise ValueError(f"only the latest {EDIT_WINDOW} expenses can be edited")

    new_amount = None
    if amount is not None:
        try:
            new_amount = float(amount)
        except (TypeError, ValueError):
            raise ValueError("amount must be a number") from None
        if new_amount <= 0:
            raise ValueError("amount must be positive")

    new_category = str(category or "").strip() or None
    new_note = str(note).strip() or None if note is not None else None
    if new_amount is None and new_category is None and new_note is None:
        raise ValueError("provide an amount, category, and/or note to change")

    latest = db.latest_expenses(user_id, EDIT_WINDOW)
    if which > len(latest):
        raise ValueError(f"not enough expenses: only the latest {EDIT_WINDOW} can be edited")
    row = latest[which - 1]
    updated = db.update_expense(user_id, row["id"], amount=new_amount, category=new_category, note=new_note)
    if updated is None:
        return None
    return row, updated
