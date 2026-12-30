from datetime import datetime, timedelta

import pytest

from utils.validators import (
    ALLOWED_PURPOSES,
    MAX_HOUR,
    MIN_HOUR,
    validate_backup_code,
    validate_date,
    validate_email,
    validate_hour,
    validate_purpose,
)


def test_validate_date_valid_window():
    today = datetime.now().date()
    assert validate_date(today.strftime("%Y-%m-%d")) == (True, "")
    assert validate_date((today + timedelta(days=14)).strftime("%Y-%m-%d")) == (True, "")


def test_validate_date_out_of_range_and_bad_format():
    today = datetime.now().date()

    ok, msg = validate_date((today - timedelta(days=1)).strftime("%Y-%m-%d"))
    assert not ok and "past" in msg.lower()

    ok, msg = validate_date((today + timedelta(days=15)).strftime("%Y-%m-%d"))
    assert not ok and "14" in msg

    ok, msg = validate_date((today + timedelta(days=8)).strftime("%Y-%m-%d"), max_days_ahead=7)
    assert not ok and "7" in msg

    assert validate_date("2026-02-30")[0] is False
    assert validate_date("30-12-2026")[0] is False
    assert validate_date(None)[0] is False


@pytest.mark.parametrize("hour", [MIN_HOUR, 12, MAX_HOUR])
def test_validate_hour_valid(hour):
    assert validate_hour(hour) == (True, "")


@pytest.mark.parametrize("hour", [7, 20, -1, True, False, "10", 10.5, None])
def test_validate_hour_invalid(hour):
    ok, _ = validate_hour(hour)
    assert ok is False


def test_validate_purpose():
    for purpose in ALLOWED_PURPOSES:
        assert validate_purpose(purpose) == (True, "")
    assert validate_purpose("  EXAM_PREP  ") == (True, "")
    assert validate_purpose("gaming")[0] is False
    assert validate_purpose("")[0] is False
    assert validate_purpose(123)[0] is False


def test_validate_email():
    assert validate_email("devanshi@ljku.edu.in") is True
    assert validate_email("  user.name+1@gmail.com  ") is True
    assert validate_email("not-an-email") is False
    assert validate_email("a@b") is False
    assert validate_email("a@b.c") is False
    assert validate_email("") is False
    assert validate_email(None) is False


def test_validate_backup_code():
    assert validate_backup_code("AB12cd34") is True
    assert validate_backup_code("  12345678  ") is True
    assert validate_backup_code("SHORT1") is False
    assert validate_backup_code("TOOLONG12") is False
    assert validate_backup_code("AB12-D34") is False
    assert validate_backup_code(None) is False