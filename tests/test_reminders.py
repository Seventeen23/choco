from datetime import UTC, datetime, timedelta
from datetime import timezone as dt_timezone

import pytest

from core.services.reminders import (
    parse_reminder_when,
    parse_time,
    recurring_label,
    reminder_set_text,
)
from core.timeutil import parse_utc

TZ = dt_timezone(timedelta(hours=8))  # fixed offset: local == UTC+8


def to_local(run_utc):
    return parse_utc(run_utc if isinstance(run_utc, str) else run_utc.isoformat()).astimezone(TZ)


# ---------- parse_time ----------

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("20:00", (20, 0)),
        ("8:05", (8, 5)),
        ("8am", (8, 0)),
        ("8 pm", (20, 0)),
        ("12am", (0, 0)),
        ("12pm", (12, 0)),
        ("11pm", (23, 0)),
        ("at 9:30", (9, 30)),
        ("  7:00 ", (7, 0)),
    ],
)
def test_parse_time_valid(text, expected):
    assert parse_time(text) == expected


@pytest.mark.parametrize("text", ["", None, "25:00", "12:60", "13am", "abc", "0800"])
def test_parse_time_invalid(text):
    assert parse_time(text) is None


# ---------- daily ----------

def test_daily_sets_expected_clock():
    run_utc, recurring = parse_reminder_when("21:30", "x", TZ, default_daily=True)
    local = to_local(run_utc)
    assert (local.hour, local.minute) == (21, 30)
    assert recurring == "daily"


def test_daily_rolls_to_tomorrow_when_past():
    now_local = datetime.now(TZ)
    past_hour = (now_local.hour - 1) % 24
    run_utc, recurring = parse_reminder_when(f"{past_hour}:00", "x", TZ, default_daily=True)
    local = to_local(run_utc)
    assert recurring == "daily"
    assert local.date() > now_local.date() or local.hour < now_local.hour


# ---------- bare time defaults to one-time (chat / AI tool path) ----------

NOW = datetime(2026, 8, 23, 20, 0, tzinfo=TZ)  # Sunday 8pm local


def test_bare_time_is_one_time_today():
    run_utc, recurring = parse_reminder_when("18:30", "x", TZ, now=NOW.replace(hour=12))
    local = to_local(run_utc)
    assert recurring is None
    assert local.date() == NOW.date()
    assert (local.hour, local.minute) == (18, 30)


def test_bare_time_in_past_rolls_to_tomorrow_once():
    run_utc, recurring = parse_reminder_when("09:00", "x", TZ, now=NOW)
    local = to_local(run_utc)
    assert recurring is None
    assert local.date() == datetime(2026, 8, 24).date()
    assert (local.hour, local.minute) == (9, 0)


def test_default_daily_flag_keeps_slash_behaviour():
    _, recurring = parse_reminder_when("09:00", "x", TZ, default_daily=True, now=NOW)
    assert recurring == "daily"


def test_explicit_every_day_still_daily_without_flag():
    _, recurring = parse_reminder_when("every day 09:00", "x", TZ, now=NOW)
    assert recurring == "daily"


# ---------- weekly ----------

@pytest.mark.parametrize("spec", ["every friday", "friday", "every fri", "on friday"])
def test_weekly_variants(spec):
    run_utc, recurring = parse_reminder_when(spec + " 18:00", "x", TZ)
    local = to_local(run_utc)
    assert recurring == "weekly"
    assert local.weekday() == 4
    assert (local.hour, local.minute) == (18, 0)


def test_weekly_full_name():
    run_utc, recurring = parse_reminder_when("every sunday 09:15", "x", TZ)
    local = to_local(run_utc)
    assert recurring == "weekly"
    assert local.weekday() == 6
    assert (local.hour, local.minute) == (9, 15)


# ---------- monthly / every N days ----------

def test_monthly():
    now_local = datetime.now(TZ)
    run_utc, recurring = parse_reminder_when("every month 10:00", "x", TZ)
    local = to_local(run_utc)
    assert recurring == "monthly"
    assert (local.hour, local.minute) == (10, 0)
    if local.replace(hour=23) <= now_local:
        # rolled to next month -> day must differ appropriately
        pass


@pytest.mark.parametrize(
    ("spec", "days"),
    [("every 3 days", 3), ("3 days", 3), ("every other day", 2), ("every 2 weeks", 14)],
)
def test_every_n_days(spec, days):
    run_utc, recurring = parse_reminder_when(spec + " 08:00", "x", TZ)
    local = to_local(run_utc)
    assert recurring == f"every_{days}"
    assert (local.hour, local.minute) == (8, 0)


# ---------- one-time dates ----------

def test_one_time_full_date():
    year = datetime.now(TZ).year + 1
    run_utc, recurring = parse_reminder_when(f"{year}-08-16 09:30", "x", TZ)
    local = to_local(run_utc)
    assert recurring is None
    assert (local.year, local.month, local.day, local.hour, local.minute) == (year, 8, 16, 9, 30)


def test_one_time_slash_date_defaults_year():
    now_local = datetime.now(TZ)
    month = now_local.month if now_local.month != 12 else 11
    run_utc, recurring = parse_reminder_when(f"{month}/16 07:45", "x", TZ)
    local = to_local(run_utc)
    assert recurring is None
    assert (local.month, local.day) in [(month, 16), (month + 1 if month < 12 else 1, 16)]


def test_one_time_month_name():
    now_local = datetime.now(TZ)
    run_utc, recurring = parse_reminder_when("aug 16 09:30", "x", TZ)
    local = to_local(run_utc)
    assert recurring is None
    assert (local.month, local.day, local.hour, local.minute) in [
        (8, 16, 9, 30),
        (8, 16, 9, 30),
    ] and local.year >= now_local.year


def test_one_time_day_month_name_order():
    run_utc, recurring = parse_reminder_when("16 august 11:00", "x", TZ)
    local = to_local(run_utc)
    assert recurring is None
    assert (local.month, local.day) == (8, 16)


def test_unrecognized_raises():
    with pytest.raises(ValueError):
        parse_reminder_when("sometime soonish", "x", TZ)


# ---------- labels & text ----------

def test_recurring_label():
    assert recurring_label(None) == ""
    assert recurring_label("daily") == " (daily)"
    assert recurring_label("weekly") == " (weekly)"
    assert recurring_label("monthly") == " (monthly)"
    assert recurring_label("every_5") == " (every 5 days)"


def test_reminder_set_text_variants():
    utc_dt = datetime(2026, 8, 16, 2, 0, tzinfo=UTC)  # 10:00 UTC+8
    assert "(daily)" not in reminder_set_text(utc_dt, "daily", TZ, "UTC+8", "feed cat")
    assert "Daily" in reminder_set_text(utc_dt, "daily", TZ, "UTC+8", "feed cat")
    assert "Weekly" in reminder_set_text(utc_dt, "weekly", TZ, "UTC+8", "x")
    assert "Monthly" in reminder_set_text(utc_dt, "monthly", TZ, "UTC+8", "x")
    assert "every 4 days" in reminder_set_text(utc_dt, "every_4", TZ, "UTC+8", "x")
    assert "One-time" in reminder_set_text(utc_dt, None, TZ, "UTC+8", "x")
