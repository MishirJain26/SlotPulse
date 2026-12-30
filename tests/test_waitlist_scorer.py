from datetime import datetime, timezone

import pytest

from services.waitlist_scorer import (
    W_FAIRNESS,
    W_RELIABILITY,
    W_URGENCY,
    W_WAIT,
    compute_waitlist_score,
    rank_waitlist,
)


def test_weights_sum_to_one():
    assert W_FAIRNESS + W_URGENCY + W_RELIABILITY + W_WAIT == pytest.approx(1.0)


def test_compute_waitlist_score_examples():
    assert compute_waitlist_score(80, 100, 90, 50) == 85.00
    assert compute_waitlist_score(100, 75, 80, 25) == 81.00
    assert compute_waitlist_score(20, 25, 60, 100) == 37.50
    assert compute_waitlist_score(33.33, 33.33, 33.33, 33.33) == 33.33


def test_rank_waitlist_orders_by_score_desc():
    entries = [
        {
            "user_id": "STU-209",
            "fairness": 20,
            "urgency": 25,
            "reliability": 60,
            "wait_time": 100,
            "created_at": "2026-12-28T07:05:00",
        },
        {
            "user_id": "STU-204",
            "fairness": 80,
            "urgency": 100,
            "reliability": 90,
            "wait_time": 50,
            "created_at": "2026-12-28T08:05:00",
        },
        {
            "user_id": "STU-215",
            "fairness": 100,
            "urgency": 75,
            "reliability": 80,
            "wait_time": 25,
            "created_at": "2026-12-28T08:35:00",
        },
    ]

    ranked = rank_waitlist(entries)
    assert [r["user_id"] for r in ranked] == ["STU-204", "STU-215", "STU-209"]
    assert [r["score"] for r in ranked] == [85.0, 81.0, 37.5]


def test_rank_waitlist_tie_breaks_by_earliest_timestamp():
    entries = [
        {
            "user_id": "STU-230",
            "fairness": 75,
            "urgency": 50,
            "reliability": 60,
            "wait_time": 80,
            "created_at": "2026-12-28T11:24:00",
        },
        {
            "user_id": "STU-222",
            "fairness": 50,
            "urgency": 50,
            "reliability": 100,
            "wait_time": 100,
            "created_at": "2026-12-28T10:00:00",
        },
    ]

    ranked = rank_waitlist(entries)
    assert [r["user_id"] for r in ranked] == ["STU-222", "STU-230"]
    assert [r["score"] for r in ranked] == [65.0, 65.0]


def test_rank_waitlist_final_tie_break_by_user_id_and_empty():
    same_time = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)
    entries = [
        {"user_id": "STU-102", "fairness": 50, "urgency": 50, "reliability": 50, "wait_time": 50, "created_at": same_time},
        {"user_id": "STU-101", "fairness": 50, "urgency": 50, "reliability": 50, "wait_time": 50, "created_at": same_time},
    ]

    ranked = rank_waitlist(entries)
    assert [r["user_id"] for r in ranked] == ["STU-101", "STU-102"]
    assert rank_waitlist([]) == []