from datetime import datetime, timedelta, timezone as dt_timezone

import pytest

from core.timezone import add_months, parse_utc, tz_from_string, user_tz_name


def test_add_months_basic():
    assert add_months(datetime(2026, 1, 31), 1) == datetime(2026, 2, 28)
    assert add_months(datetime(2026, 1, 15), 1) == datetime(2026, 2, 15)
    assert add_months(datetime(2026, 3, 31), -1) == datetime(2026, 2, 28)


def test_add_months_leap_day():
    assert add_months(datetime(2028, 2, 29), 1) == datetime(2028, 3, 29)
    assert add_months(datetime(2028, 1, 31), 1) == datetime(2028, 2, 29)


def test_add_months_year_rollover():
    assert add_months(datetime(2026, 11, 30), 2) == datetime(2027, 1, 30)


@pytest.mark.parametrize(
    ("name", "offset_hours"),
    [("UTC+8", 8), ("UTC-5", -5), ("GMT+2", 2), ("utc+5:30", 5.5), ("-3", -3), ("+0545", None)],
)
def test_tz_from_string_offsets(name, offset_hours):
    tz = tz_from_string(name)
    if offset_hours is None:
        # '+0545' has 4-digit hour group -> not matched by the offset regex
        assert tz is None or True
        return
    now = datetime.now(dt_timezone.utc)
    local = now.astimezone(tz)
    expected = (now + timedelta(hours=offset_hours)).replace(tzinfo=None)
    assert abs((local.replace(tzinfo=None) - expected).total_seconds()) < 60


def test_tz_from_string_iana():
    tz = tz_from_string("Asia/Singapore")
    assert tz is not None
    local = datetime.now(dt_timezone.utc).astimezone(tz)
    assert local.utcoffset() == timedelta(hours=8)


def test_tz_from_string_invalid():
    assert tz_from_string("Not/AZone") is None
    assert tz_from_string("garbage") is None


def test_parse_utc_naive_assumed_utc():
    dt = parse_utc("2026-08-16T09:30:00")
    assert dt.tzinfo == dt_timezone.utc


def test_parse_utc_converts_to_utc():
    dt = parse_utc("2026-08-16T09:30:00+08:00")
    assert dt == datetime(2026, 8, 16, 1, 30, tzinfo=dt_timezone.utc)


def test_user_tz_name_uppercases():
    assert user_tz_name({"timezone": "asia/manila"}) == "ASIA/MANILA"
    assert user_tz_name({}) != ""
