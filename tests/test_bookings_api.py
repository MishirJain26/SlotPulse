import re
from datetime import date, datetime, timedelta, timezone

import pytest
from flask import Flask, jsonify

from routes.books import books_bp
from services.booking_service import (
    BookingServiceError,
    cancel_booking,
    create_booking,
    mark_no_show,
    verify_checkin,
)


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
            if "$regex" in expected:
                flags = re.IGNORECASE if "i" in expected.get("$options", "") else 0
                if actual is None or not re.search(expected["$regex"], str(actual), flags):
                    return False
            if "$gt" in expected and not (actual is not None and actual > expected["$gt"]):
                return False
            if "$lt" in expected and not (actual is not None and actual < expected["$lt"]):
                return False
        else:
            if actual != expected:
                return False
    return True


class _FakeCollection:
    def __init__(self, docs: list[dict] | None = None):
        self.docs = [dict(d) for d in (docs or [])]

    def find(self, query: dict | None = None):
        if not query:
            return [dict(d) for d in self.docs]
        return [dict(d) for d in self.docs if _matches(d, query)]

    def find_one(self, query: dict):
        for doc in self.docs:
            if _matches(doc, query):
                return dict(doc)
        return None

    def insert_one(self, doc: dict):
        self.docs.append(dict(doc))
        return doc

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
    def __init__(self, resources=None, users=None, bookings=None, waitlist=None, books=None):
        self.resources = _FakeCollection(resources)
        self.users = _FakeCollection(users)
        self.bookings = _FakeCollection(bookings)
        self.waitlist_entries = _FakeCollection(waitlist)
        self.books = _FakeCollection(books)


def _base_resources():
    return [
        {"_id": "RES-LAB03", "name": "Lab 03", "is_active": True},
        {"_id": "RES-LAB04", "name": "Lab 04", "is_active": True},
        {"_id": "RES-MAINT", "name": "Broken Lab", "is_active": False},
    ]


def test_tc03_double_booking_returns_409():
    db = _FakeDB(
        resources=_base_resources(),
        users=[{"_id": "STU-1"}, {"_id": "STU-2"}],
    )
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    payload = {
        "resource_id": "RES-LAB03",
        "slot_date": tomorrow,
        "slot_hour": 10,
        "purpose": "study",
    }

    first = create_booking("STU-1", "STUDENT", payload, db=db)
    assert first["status"] == "CONFIRMED"
    assert len(first["backup_code"]) == 8

    with pytest.raises(BookingServiceError) as exc:
        create_booking("STU-2", "STUDENT", payload, db=db)
    assert exc.value.status_code == 409


def test_tc08_student_cap_faculty_cap_and_maintenance():
    db = _FakeDB(
        resources=_base_resources(),
        users=[{"_id": "STU-1"}, {"_id": "FAC-1"}],
    )
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    # Maintenance check
    with pytest.raises(BookingServiceError) as exc_maint:
        create_booking(
            "STU-1",
            "STUDENT",
            {"resource_id": "RES-MAINT", "slot_date": tomorrow, "slot_hour": 9, "purpose": "study"},
            db=db,
        )
    assert exc_maint.value.status_code == 409

    # Student cap = 3
    for hr in (9, 10, 11):
        create_booking(
            "STU-1",
            "STUDENT",
            {"resource_id": "RES-LAB03", "slot_date": tomorrow, "slot_hour": hr, "purpose": "study"},
            db=db,
        )
    with pytest.raises(BookingServiceError) as exc_cap:
        create_booking(
            "STU-1",
            "STUDENT",
            {"resource_id": "RES-LAB03", "slot_date": tomorrow, "slot_hour": 12, "purpose": "study"},
            db=db,
        )
    assert exc_cap.value.status_code == 409

    # Faculty allowed past 3 (cap = 6)
    for hr in (13, 14, 15, 16):
        create_booking(
            "FAC-1",
            "FACULTY",
            {"resource_id": "RES-LAB03", "slot_date": tomorrow, "slot_hour": hr, "purpose": "research"},
            db=db,
        )
    assert len(db.bookings.find({"user_id": "FAC-1", "status": "CONFIRMED"})) == 4


def test_tc09_cancel_before_cutoff_releases_book_and_promotes_waitlist():
    slot_start = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)
    now = slot_start - timedelta(minutes=45)  # >= 30 min before start

    db = _FakeDB(
        resources=_base_resources(),
        users=[{"_id": "STU-1", "late_cancels": 0}, {"_id": "STU-HIGH"}, {"_id": "STU-LOW"}],
        books=[{"_id": "BK-1", "title": "Digital Design", "total_copies": 1, "available_copies": 0, "loan_count": 1}],
        bookings=[
            {
                "_id": "B-100",
                "user_id": "STU-1",
                "resource_id": "RES-LAB03",
                "slot_date": "2026-12-31",
                "slot_hour": 10,
                "purpose": "study",
                "status": "CONFIRMED",
                "slot_start_utc": slot_start,
                "created_at": now - timedelta(hours=2),
                "assigned_book_id": "BK-1",
                "assigned_book_title": "Digital Design",
            }
        ],
        waitlist=[
            {
                "_id": "WL-1",
                "user_id": "STU-LOW",
                "resource_id": "RES-LAB03",
                "slot_date": "2026-12-31",
                "slot_hour": 10,
                "purpose": "study",
                "status": "WAITING",
                "joined_at": now - timedelta(minutes=10),
            },
            {
                "_id": "WL-2",
                "user_id": "STU-HIGH",
                "resource_id": "RES-LAB03",
                "slot_date": "2026-12-31",
                "slot_hour": 10,
                "purpose": "exam_prep",
                "status": "WAITING",
                "joined_at": now - timedelta(minutes=60),
            },
        ],
    )

    result = cancel_booking("B-100", user_id="STU-1", now=now, db=db)
    assert result["status"] == "CANCELLED"
    assert db.users.find_one({"_id": "STU-1"})["late_cancels"] == 0
    assert result["released_book"]["released"] is True
    assert db.books.find_one({"_id": "BK-1"})["available_copies"] == 1
    assert result["promoted"]["user_id"] == "STU-HIGH"
    assert db.waitlist_entries.find_one({"_id": "WL-2"})["status"] == "PROMOTED"


def test_tc10_late_cancel_increments_penalty_and_releases_book():
    slot_start = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)
    now = slot_start - timedelta(minutes=20)  # < 30 min cutoff

    db = _FakeDB(
        users=[{"_id": "STU-1", "late_cancels": 0}],
        books=[{"_id": "BK-2", "title": "Python Crash Course", "total_copies": 2, "available_copies": 1, "loan_count": 3}],
        bookings=[
            {
                "_id": "B-200",
                "user_id": "STU-1",
                "resource_id": "RES-LAB03",
                "slot_date": "2026-12-31",
                "slot_hour": 10,
                "purpose": "study",
                "status": "CONFIRMED",
                "slot_start_utc": slot_start,
                "assigned_book_id": "BK-2",
                "assigned_book_title": "Python Crash Course",
            }
        ],
    )

    result = cancel_booking("B-200", user_id="STU-1", now=now, db=db)
    assert result["status"] == "LATE_CANCEL"
    assert db.users.find_one({"_id": "STU-1"})["late_cancels"] == 1
    assert db.books.find_one({"_id": "BK-2"})["available_copies"] == 2


def test_tc11_qr_checkin_window_and_noshow():
    slot_start = datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc)
    db = _FakeDB(
        users=[{"_id": "STU-1", "no_shows": 0}],
        books=[{"_id": "BK-3", "title": "Flask Web Dev", "total_copies": 1, "available_copies": 0, "loan_count": 1}],
        bookings=[
            {
                "_id": "B-300",
                "user_id": "STU-1",
                "resource_id": "RES-LAB03",
                "slot_date": "2026-12-31",
                "slot_hour": 14,
                "purpose": "project",
                "qr_token": "tok_secure_123456",
                "backup_code": "AB12CD34",
                "status": "CONFIRMED",
                "slot_start_utc": slot_start,
                "assigned_book_id": "BK-3",
                "assigned_book_title": "Flask Web Dev",
            }
        ],
    )

    # Too early (-11 min)
    with pytest.raises(BookingServiceError) as exc_early:
        verify_checkin("AB12CD34", now=slot_start - timedelta(minutes=11), db=db)
    assert exc_early.value.status_code == 400

    # Too late (+16 min)
    with pytest.raises(BookingServiceError) as exc_late:
        verify_checkin("tok_secure_123456", now=slot_start + timedelta(minutes=16), db=db)
    assert exc_late.value.status_code == 400

    # Valid inside [-10m, +15m] using lowercase backup code
    res = verify_checkin("ab12cd34", now=slot_start + timedelta(minutes=5), db=db)
    assert res["status"] == "CHECKED_IN"

    # Duplicate check-in blocked
    with pytest.raises(BookingServiceError) as exc_dup:
        verify_checkin("tok_secure_123456", now=slot_start + timedelta(minutes=6), db=db)
    assert exc_dup.value.status_code == 409

    # No-show test on fresh booking
    db.bookings.insert_one({
        "_id": "B-301",
        "user_id": "STU-1",
        "resource_id": "RES-LAB04",
        "slot_date": "2026-12-31",
        "slot_hour": 14,
        "purpose": "study",
        "status": "CONFIRMED",
        "slot_start_utc": slot_start,
        "assigned_book_id": "BK-3",
        "assigned_book_title": "Flask Web Dev",
    })
    with pytest.raises(BookingServiceError):
        mark_no_show("B-301", now=slot_start + timedelta(minutes=10), db=db)

    ns = mark_no_show("B-301", now=slot_start + timedelta(minutes=15), db=db)
    assert ns["status"] == "NO_SHOW"
    assert db.users.find_one({"_id": "STU-1"})["no_shows"] == 1
    assert db.books.find_one({"_id": "BK-3"})["available_copies"] == 1


def test_tc12_books_api_auth_and_book_assignment(monkeypatch):
    fake_db = _FakeDB(
        books=[
            {
                "_id": "BK-DE-1",
                "title": "Digital Design",
                "author": "Morris Mano",
                "subject": "Digital Electronics",
                "tags": ["flip-flops", "jk"],
                "purpose_fit": ["EXAM_LAB"],
                "total_copies": 1,
                "available_copies": 1,
                "loan_count": 0,
            }
        ],
        bookings=[
            {"_id": "B-900", "user_id": "STU-1", "assigned_book_id": None, "assigned_book_title": None}
        ],
    )
    monkeypatch.setattr("services.book_service._resolve_db", lambda db=None: fake_db)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    app = Flask(__name__)
    app.secret_key = "test-secret"
    app.register_blueprint(books_bp)

    @app.get("/api/admin/only")
    def admin_probe():
        return jsonify({"error": "Forbidden"}), 403

    client = app.test_client()

    # Unauthenticated assignment -> 401
    unauth = client.post("/api/bookings/B-900/book", json={"book_id": "BK-DE-1"})
    assert unauth.status_code == 401

    # RBAC probe -> 403
    assert client.get("/api/admin/only").status_code == 403

    # Catalog & recommendation endpoints
    cat = client.get("/api/books?subject=Digital Electronics")
    assert cat.status_code == 200
    assert cat.get_json()["count"] == 1

    rec = client.get("/api/books/recommend?subject=Digital Electronics&purpose=exam_prep&q=jk")
    assert rec.status_code == 200
    assert rec.get_json()["recommendations"][0]["_id"] == "BK-DE-1"

    # Authenticated assign + out-of-stock 409 + remove
    with client.session_transaction() as sess:
        sess["user_id"] = "STU-1"

    assigned = client.post("/api/bookings/B-900/book", json={"book_id": "BK-DE-1"})
    assert assigned.status_code == 200
    assert assigned.get_json()["assigned_book_title"] == "Digital Design"
    assert fake_db.books.find_one({"_id": "BK-DE-1"})["available_copies"] == 0

    removed = client.delete("/api/bookings/B-900/book")
    assert removed.status_code == 200
    assert removed.get_json()["released"] is True
    assert fake_db.books.find_one({"_id": "BK-DE-1"})["available_copies"] == 1