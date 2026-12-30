import json
import urllib.error
import urllib.request

import pytest

from services.book_service import (
    BookServiceError,
    assign_book_to_booking,
    release_book_for_booking,
    reserve_book_copy,
)
from services.recommender_service import recommend_books


class _FakeResult:
    def __init__(self, matched_count: int, modified_count: int):
        self.matched_count = matched_count
        self.modified_count = modified_count


def _matches(doc: dict, query: dict) -> bool:
    for key, expected in query.items():
        if key == "$expr":
            if "$lt" in expected:
                left, right = expected["$lt"]
                lv = doc.get(left.lstrip("$")) if isinstance(left, str) and left.startswith("$") else left
                rv = doc.get(right.lstrip("$")) if isinstance(right, str) and right.startswith("$") else right
                if not (lv < rv):
                    return False
            continue
        actual = doc.get(key)
        if isinstance(expected, dict):
            if "$gt" in expected and not (actual is not None and actual > expected["$gt"]):
                return False
            if "$lt" in expected and not (actual is not None and actual < expected["$lt"]):
                return False
        else:
            if actual != expected:
                return False
    return True


class _FakeCollection:
    def __init__(self, docs: list[dict]):
        self.docs = [dict(d) for d in docs]

    def find(self, query: dict | None = None):
        if not query:
            return [dict(d) for d in self.docs]
        return [dict(d) for d in self.docs if _matches(d, query)]

    def find_one(self, query: dict):
        for doc in self.docs:
            if _matches(doc, query):
                return dict(doc)
        return None

    def update_one(self, query: dict, update: dict) -> _FakeResult:
        for doc in self.docs:
            if _matches(doc, query):
                changed = False
                for k, v in update.get("$set", {}).items():
                    if doc.get(k) != v:
                        doc[k] = v
                        changed = True
                for k, v in update.get("$inc", {}).items():
                    doc[k] = doc.get(k, 0) + v
                    changed = True
                return _FakeResult(1, 1 if changed else 0)
        return _FakeResult(0, 0)

    def find_one_and_update(self, query: dict, update: dict, return_document=None):
        for doc in self.docs:
            if _matches(doc, query):
                before = dict(doc)
                for k, v in update.get("$set", {}).items():
                    doc[k] = v
                for k, v in update.get("$inc", {}).items():
                    doc[k] = doc.get(k, 0) + v
                return dict(doc) if return_document else before
        return None


class _FakeDB:
    def __init__(self, books: list[dict], bookings: list[dict]):
        self.books = _FakeCollection(books)
        self.bookings = _FakeCollection(bookings)


def _sample_books() -> list[dict]:
    return [
        {
            "_id": "BK-DE-1",
            "title": "Digital Design",
            "author": "Morris Mano",
            "subject": "Digital Electronics",
            "tags": ["flip-flops", "jk", "master-slave"],
            "purpose_fit": ["EXAM_LAB", "PROJECT_VIVA"],
            "total_copies": 2,
            "available_copies": 2,
            "loan_count": 5,
        },
        {
            "_id": "BK-DE-2",
            "title": "Logic Circuits Primer",
            "author": "A. Rao",
            "subject": "Digital Electronics",
            "tags": ["gates", "k-map"],
            "purpose_fit": ["SELF_STUDY"],
            "total_copies": 3,
            "available_copies": 3,
            "loan_count": 2,
        },
        {
            "_id": "BK-PY-1",
            "title": "Flask & NumPy Lab",
            "author": "R. Shah",
            "subject": "Python-1",
            "tags": ["flask", "numpy"],
            "purpose_fit": ["EXAM_LAB"],
            "total_copies": 2,
            "available_copies": 2,
            "loan_count": 4,
        },
        {
            "_id": "BK-OUT",
            "title": "Unavailable DE Book",
            "author": "N. Patel",
            "subject": "Digital Electronics",
            "tags": ["flip-flops"],
            "purpose_fit": ["EXAM_LAB"],
            "total_copies": 1,
            "available_copies": 0,
            "loan_count": 20,
        },
    ]


class _FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_local_ranking_excludes_zero_stock(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = recommend_books(
        _sample_books(),
        subject="Digital Electronics",
        purpose="exam_prep",
        query="jk flip flops",
    )
    assert res["mode"] == "local"
    ids = [r["_id"] for r in res["recommendations"]]
    assert ids == ["BK-DE-1", "BK-DE-2", "BK-PY-1"]
    assert "BK-OUT" not in ids


def test_fallback_to_local_when_ai_fails(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")

    def _boom(*args, **kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)

    res = recommend_books(
        _sample_books(),
        subject="Digital Electronics",
        purpose="exam_prep",
        query="jk flip flops",
    )
    assert res["mode"] == "local"
    assert res["recommendations"][0]["_id"] == "BK-DE-1"


def test_ai_rerank_uses_valid_ids_and_ignores_hallucinated(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")

    ai_json = json.dumps([
        {"id": "BK-DE-2", "reason": "Best quick basics refresher."},
        {"id": "FAKE-999", "reason": "Should be ignored."},
        {"id": "BK-DE-1", "reason": "Covers JK flip-flops directly."},
    ])
    fake_payload = {
        "candidates": [{"content": {"parts": [{"text": f"```json\n{ai_json}\n```"}]}}]
    }
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeHTTPResponse(fake_payload),
    )

    res = recommend_books(
        _sample_books(),
        subject="Digital Electronics",
        purpose="exam_prep",
        query="jk flip flops",
    )
    assert res["mode"] == "ai"
    assert [r["_id"] for r in res["recommendations"]] == ["BK-DE-2", "BK-DE-1", "BK-PY-1"]
    assert res["recommendations"][0]["reason"] == "Best quick basics refresher."


def test_reserve_last_copy_then_409():
    db = _FakeDB(
        books=[{"_id": "BK-1", "title": "One Copy", "total_copies": 1, "available_copies": 1, "loan_count": 0}],
        bookings=[],
    )
    updated = reserve_book_copy("BK-1", db=db)
    assert updated["available_copies"] == 0
    assert updated["loan_count"] == 1

    with pytest.raises(BookServiceError) as exc:
        reserve_book_copy("BK-1", db=db)
    assert exc.value.status_code == 409


def test_assign_swap_keeps_old_book_on_409():
    db = _FakeDB(
        books=[
            {"_id": "BK-OLD", "title": "Old Book", "total_copies": 1, "available_copies": 0, "loan_count": 1},
            {"_id": "BK-EMPTY", "title": "Empty Book", "total_copies": 1, "available_copies": 0, "loan_count": 1},
        ],
        bookings=[
            {"_id": "B-1", "user_id": "STU-1", "assigned_book_id": "BK-OLD", "assigned_book_title": "Old Book"}
        ],
    )
    with pytest.raises(BookServiceError) as exc:
        assign_book_to_booking("B-1", "BK-EMPTY", user_id="STU-1", db=db)
    assert exc.value.status_code == 409
    assert db.bookings.find_one({"_id": "B-1"})["assigned_book_id"] == "BK-OLD"


def test_release_book_for_booking_restores_copy_once():
    db = _FakeDB(
        books=[{"_id": "BK-1", "title": "Digital Design", "total_copies": 2, "available_copies": 1, "loan_count": 1}],
        bookings=[
            {"_id": "B-1", "user_id": "STU-1", "assigned_book_id": "BK-1", "assigned_book_title": "Digital Design"}
        ],
    )
    first = release_book_for_booking("B-1", db=db)
    assert first == {"released": True, "booking_id": "B-1", "book_id": "BK-1"}
    assert db.books.find_one({"_id": "BK-1"})["available_copies"] == 2
    assert db.bookings.find_one({"_id": "B-1"})["assigned_book_id"] is None

    second = release_book_for_booking("B-1", db=db)
    assert second["released"] is False
    assert db.books.find_one({"_id": "BK-1"})["available_copies"] == 2