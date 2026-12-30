import re
import secrets
import string
from datetime import datetime, timedelta, timezone

try:
    from pymongo.errors import DuplicateKeyError
except ImportError:
    class DuplicateKeyError(Exception):
        pass

from services.book_service import release_book_for_booking
from services.waitlist_scorer import rank_waitlist
from utils.validators import (
    validate_backup_code,
    validate_date,
    validate_hour,
    validate_purpose,
)

# Role-based booking limits
ROLE_LIMITS = {
    "STUDENT": 3,
    "FACULTY": 6,
    "LAB_ASSISTANT": 6,
    "ADMIN": 10,
}
ROLE_MAX_DAYS = {
    "STUDENT": 7,
    "FACULTY": 14,
    "LAB_ASSISTANT": 14,
    "ADMIN": 14,
}

# Time-window rules (in minutes)
CANCEL_CUTOFF_MINUTES = 30
PROMOTION_MIN_MINUTES = 5
CHECKIN_EARLY_MINUTES = 10
CHECKIN_LATE_MINUTES = 15

# Purpose urgency mapping (0–100) for waitlist scoring (supports both cases)
PURPOSE_URGENCY_MAP = {
    "exam_prep": 100.0,
    "exam_lab": 100.0,
    "project": 85.0,
    "project_viva": 85.0,
    "research": 75.0,
    "assignment": 60.0,
    "workshop": 55.0,
    "meeting": 45.0,
    "study": 35.0,
    "self_study": 35.0,
}

RESOURCE_ID_PATTERN = re.compile(r"^RES-[A-Z0-9-]{2,16}$")
_BACKUP_ALPHABET = string.ascii_uppercase + string.digits


class BookingServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _resolve_db(db=None):
    if db is not None:
        return db
    from db.client import get_db

    return get_db()


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _ensure_utc(value) -> datetime:
    if isinstance(value, str):
        dt = datetime.fromisoformat(value)
    elif isinstance(value, datetime):
        dt = value
    else:
        raise ValueError("Invalid datetime value.")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _slot_start_utc(slot_date: str, slot_hour: int) -> datetime:
    d = datetime.strptime(slot_date, "%Y-%m-%d").date()
    return datetime(d.year, d.month, d.day, slot_hour, 0, tzinfo=timezone.utc)


def _generate_tokens() -> tuple[str, str]:
    """Use Track C's qr_service when implemented; fallback keeps bookings working."""
    try:
        from services.qr_service import generate_tokens

        return generate_tokens()
    except (ImportError, AttributeError):
        qr_token = secrets.token_urlsafe(16)
        backup_code = "".join(secrets.choice(_BACKUP_ALPHABET) for _ in range(8))
        return qr_token, backup_code


def _log_audit(actor_id: str, event: str, ref_id: str, details: str, db=None) -> None:
    """Optionally log to Track C's audit_service if available."""
    try:
        from services.audit_service import log_event

        log_event(actor_id=actor_id, event=event, ref_id=ref_id, details=details, db=db)
    except (ImportError, AttributeError, TypeError):
        return


def _serialize_booking(doc: dict) -> dict:
    out = dict(doc)
    out["_id"] = str(out["_id"])
    for key in ("slot_start_utc", "created_at", "checked_in_at", "cancelled_at"):
        if isinstance(out.get(key), datetime):
            out[key] = out[key].isoformat()
    out.setdefault("assigned_book_id", None)
    out.setdefault("assigned_book_title", None)
    return out


def _validate_booking_payload(data: dict, role: str) -> dict:
    if not isinstance(data, dict):
        raise BookingServiceError("Request body must be a JSON object.", status_code=400)

    resource_id = str(data.get("resource_id", "")).strip().upper()
    if not RESOURCE_ID_PATTERN.match(resource_id):
        raise BookingServiceError("Invalid resource ID format (expected RES-...).", status_code=400)

    role_upper = str(role or "STUDENT").strip().upper()
    max_days = ROLE_MAX_DAYS.get(role_upper, 7)
    slot_date = str(data.get("slot_date", "")).strip()
    ok, err = validate_date(slot_date, max_days_ahead=max_days)
    if not ok:
        raise BookingServiceError(err, status_code=400)

    raw_hour = data.get("slot_hour")
    if isinstance(raw_hour, bool):
        raise BookingServiceError("Hour must be an integer.", status_code=400)
    try:
        slot_hour = int(raw_hour)
    except (TypeError, ValueError):
        raise BookingServiceError("Hour must be an integer.", status_code=400)
    ok, err = validate_hour(slot_hour)
    if not ok:
        raise BookingServiceError(err, status_code=400)

    purpose = str(data.get("purpose", "")).strip().lower()
    ok, err = validate_purpose(purpose)
    if not ok:
        raise BookingServiceError(err, status_code=400)

    return {
        "resource_id": resource_id,
        "slot_date": slot_date,
        "slot_hour": slot_hour,
        "purpose": purpose,
    }


def _fetch_user_stats(database, user_id: str, now: datetime) -> dict:
    seven_days_ago = now - timedelta(days=7)
    thirty_days_ago = now - timedelta(days=30)

    user_bookings = list(database.bookings.find({"user_id": user_id}))
    bookings_7d = 0
    checked_in_30d = 0
    no_shows_30d = 0

    for bk in user_bookings:
        created = bk.get("created_at") or bk.get("slot_start_utc")
        if created is None:
            continue
        dt = _ensure_utc(created)
        if dt >= seven_days_ago and bk.get("status") in ("CONFIRMED", "CHECKED_IN"):
            bookings_7d += 1
        if dt >= thirty_days_ago:
            if bk.get("status") == "CHECKED_IN":
                checked_in_30d += 1
            elif bk.get("status") == "NO_SHOW":
                no_shows_30d += 1

    return {
        "bookings_7d": bookings_7d,
        "checked_in_30d": checked_in_30d,
        "no_shows_30d": no_shows_30d,
    }


def _rank_waitlist_candidates(database, entries: list[dict], now: datetime) -> list[dict]:
    """Compute F, U, R, W (0–100 scale) and rank with waitlist_scorer.rank_waitlist."""
    enriched = []
    for entry in entries:
        user_id = entry["user_id"]
        stats = _fetch_user_stats(database, user_id, now)

        # Fairness (40%): fewer recent bookings = higher score
        fairness = max(0.0, 100.0 - 20.0 * stats["bookings_7d"])

        # Urgency (30%): purpose priority
        purpose_key = str(entry.get("purpose", "study")).strip().lower()
        urgency = PURPOSE_URGENCY_MAP.get(purpose_key, 50.0)

        # Reliability (20%): new users start at 80
        attempts = stats["checked_in_30d"] + stats["no_shows_30d"]
        reliability = 80.0 if attempts == 0 else (100.0 * stats["checked_in_30d"] / attempts)

        # Wait time (10%): capped at 120 minutes (2 hours)
        joined_raw = entry.get("joined_at") or entry.get("created_at") or now
        joined_dt = _ensure_utc(joined_raw)
        waited_mins = max(0.0, (now - joined_dt).total_seconds() / 60.0)
        wait_time = min(100.0, (waited_mins / 120.0) * 100.0)

        enriched.append({
            **entry,
            "fairness": fairness,
            "urgency": urgency,
            "reliability": reliability,
            "wait_time": wait_time,
            "created_at": joined_dt,
        })

    return rank_waitlist(enriched)


def _promote_next_waitlisted(database, cancelled_booking: dict, now: datetime) -> dict | None:
    entries = list(
        database.waitlist_entries.find({
            "resource_id": cancelled_booking["resource_id"],
            "slot_date": cancelled_booking["slot_date"],
            "slot_hour": cancelled_booking["slot_hour"],
            "status": "WAITING",
        })
    )
    if not entries:
        return None

    winner = _rank_waitlist_candidates(database, entries, now)[0]
    qr_token, backup_code = _generate_tokens()
    new_booking_id = f"BK-{secrets.token_hex(4).upper()}"

    database.waitlist_entries.update_one(
        {"_id": winner["_id"]},
        {"$set": {"status": "PROMOTED", "last_score": winner["score"]}},
    )
    database.bookings.insert_one({
        "_id": new_booking_id,
        "user_id": winner["user_id"],
        "resource_id": cancelled_booking["resource_id"],
        "slot_date": cancelled_booking["slot_date"],
        "slot_hour": cancelled_booking["slot_hour"],
        "purpose": winner.get("purpose", "study"),
        "qr_token": qr_token,
        "backup_code": backup_code,
        "status": "CONFIRMED",
        "slot_start_utc": cancelled_booking["slot_start_utc"],
        "created_at": now,
        "assigned_book_id": None,
        "assigned_book_title": None,
    })

    _log_audit(
        actor_id="SYSTEM",
        event="WAITLIST_PROMOTED",
        ref_id=new_booking_id,
        details=f"Promoted {winner['user_id']} (score={winner['score']})",
        db=database,
    )
    return {
        "booking_id": new_booking_id,
        "user_id": winner["user_id"],
        "score": winner["score"],
    }


def create_booking(
    user_id: str,
    role: str,
    data: dict,
    now: datetime | None = None,
    db=None,
) -> dict:
    database = _resolve_db(db)
    current_time = _utc_now(now)
    cleaned = _validate_booking_payload(data, role)

    resource = database.resources.find_one({"_id": cleaned["resource_id"]})
    if resource is None:
        raise BookingServiceError("Resource not found.", status_code=404)
    if not resource.get("is_active", True):
        raise BookingServiceError("Resource is currently under maintenance.", status_code=409)

    role_upper = str(role or "STUDENT").strip().upper()
    cap = ROLE_LIMITS.get(role_upper, 3)
    active_count = len(list(database.bookings.find({"user_id": user_id, "status": "CONFIRMED"})))
    if active_count >= cap:
        raise BookingServiceError(
            f"Active booking cap reached ({cap} active bookings allowed for {role_upper}).",
            status_code=409,
        )

    existing = database.bookings.find_one({
        "resource_id": cleaned["resource_id"],
        "slot_date": cleaned["slot_date"],
        "slot_hour": cleaned["slot_hour"],
        "status": "CONFIRMED",
    })
    if existing is not None:
        raise BookingServiceError("Slot is already booked. Join the waitlist instead.", status_code=409)

    qr_token, backup_code = _generate_tokens()
    booking_id = f"BK-{secrets.token_hex(4).upper()}"
    doc = {
        "_id": booking_id,
        "user_id": user_id,
        "resource_id": cleaned["resource_id"],
        "slot_date": cleaned["slot_date"],
        "slot_hour": cleaned["slot_hour"],
        "purpose": cleaned["purpose"],
        "qr_token": qr_token,
        "backup_code": backup_code,
        "status": "CONFIRMED",
        "slot_start_utc": _slot_start_utc(cleaned["slot_date"], cleaned["slot_hour"]),
        "created_at": current_time,
        "assigned_book_id": None,
        "assigned_book_title": None,
    }

    try:
        database.bookings.insert_one(doc)
    except DuplicateKeyError as exc:
        raise BookingServiceError("Slot is already booked. Join the waitlist instead.", status_code=409) from exc

    _log_audit(
        actor_id=user_id,
        event="BOOKING_CREATED",
        ref_id=booking_id,
        details=f"{cleaned['resource_id']} {cleaned['slot_date']} {cleaned['slot_hour']:02d}:00",
        db=database,
    )
    return _serialize_booking(doc)


def get_user_bookings(user_id: str, db=None) -> list[dict]:
    database = _resolve_db(db)
    docs = list(database.bookings.find({"user_id": user_id}))
    docs.sort(
        key=lambda d: (str(d.get("slot_date", "")), int(d.get("slot_hour", 0))),
        reverse=True,
    )
    return [_serialize_booking(d) for d in docs]


def cancel_booking(
    booking_id: str,
    user_id: str,
    now: datetime | None = None,
    db=None,
) -> dict:
    database = _resolve_db(db)
    current_time = _utc_now(now)

    bk = database.bookings.find_one({"_id": booking_id, "user_id": user_id})
    if not bk or bk.get("status") != "CONFIRMED":
        raise BookingServiceError("Active booking not found.", status_code=404)

    slot_start = _ensure_utc(bk["slot_start_utc"])
    mins_left = (slot_start - current_time).total_seconds() / 60.0
    new_status = "CANCELLED" if mins_left >= CANCEL_CUTOFF_MINUTES else "LATE_CANCEL"

    database.bookings.update_one(
        {"_id": booking_id},
        {"$set": {"status": new_status, "cancelled_at": current_time}},
    )
    if new_status == "LATE_CANCEL":
        database.users.update_one({"_id": user_id}, {"$inc": {"late_cancels": 1}})

    # Automatically release any attached reference book copy
    released_book = release_book_for_booking(booking_id, db=database)

    promoted = None
    if mins_left >= PROMOTION_MIN_MINUTES:
        promoted = _promote_next_waitlisted(database, bk, current_time)

    _log_audit(
        actor_id=user_id,
        event=f"BOOKING_{new_status}",
        ref_id=booking_id,
        details=f"mins_left={round(mins_left, 1)}",
        db=database,
    )
    return {
        "booking_id": booking_id,
        "status": new_status,
        "released_book": released_book,
        "promoted": promoted,
    }


def verify_checkin(
    token_or_code: str,
    now: datetime | None = None,
    db=None,
) -> dict:
    database = _resolve_db(db)
    current_time = _utc_now(now)
    cleaned = str(token_or_code or "").strip()
    if not cleaned:
        raise BookingServiceError("QR token or backup code is required.", status_code=400)

    if validate_backup_code(cleaned):
        bk = database.bookings.find_one({"backup_code": cleaned.upper()})
    else:
        bk = database.bookings.find_one({"qr_token": cleaned})

    if bk is None:
        raise BookingServiceError("Invalid QR token or backup code.", status_code=404)
    if bk.get("status") == "CHECKED_IN":
        raise BookingServiceError("Booking is already checked in.", status_code=409)
    if bk.get("status") != "CONFIRMED":
        raise BookingServiceError(f"Cannot check in booking with status {bk.get('status')}.", status_code=409)

    slot_start = _ensure_utc(bk["slot_start_utc"])
    earliest = slot_start - timedelta(minutes=CHECKIN_EARLY_MINUTES)
    latest = slot_start + timedelta(minutes=CHECKIN_LATE_MINUTES)

    if current_time < earliest:
        raise BookingServiceError(
            f"Check-in opens {CHECKIN_EARLY_MINUTES} minutes before the slot starts.",
            status_code=400,
        )
    if current_time > latest:
        raise BookingServiceError(
            f"Check-in window closed ({CHECKIN_LATE_MINUTES}-minute grace period expired).",
            status_code=400,
        )

    database.bookings.update_one(
        {"_id": bk["_id"]},
        {"$set": {"status": "CHECKED_IN", "checked_in_at": current_time}},
    )
    _log_audit(
        actor_id=bk["user_id"],
        event="CHECKIN_VERIFIED",
        ref_id=str(bk["_id"]),
        details=f"Verified for {bk['resource_id']}",
        db=database,
    )
    return {
        "booking_id": str(bk["_id"]),
        "status": "CHECKED_IN",
        "user_id": bk["user_id"],
        "resource_id": bk["resource_id"],
        "assigned_book_title": bk.get("assigned_book_title"),
    }


def mark_no_show(
    booking_id: str,
    now: datetime | None = None,
    force: bool = False,
    db=None,
) -> dict:
    database = _resolve_db(db)
    current_time = _utc_now(now)

    bk = database.bookings.find_one({"_id": booking_id})
    if not bk or bk.get("status") != "CONFIRMED":
        raise BookingServiceError("Active booking not found.", status_code=404)

    slot_start = _ensure_utc(bk["slot_start_utc"])
    cutoff = slot_start + timedelta(minutes=CHECKIN_LATE_MINUTES)
    if not force and current_time < cutoff:
        raise BookingServiceError(
            f"Cannot mark no-show before the {CHECKIN_LATE_MINUTES}-minute check-in grace window ends.",
            status_code=400,
        )

    database.bookings.update_one({"_id": booking_id}, {"$set": {"status": "NO_SHOW"}})
    database.users.update_one({"_id": bk["user_id"]}, {"$inc": {"no_shows": 1}})

    # Automatically release any attached reference book copy
    released_book = release_book_for_booking(booking_id, db=database)

    _log_audit(
        actor_id="ASSISTANT",
        event="BOOKING_NO_SHOW",
        ref_id=booking_id,
        details=f"No-show recorded for {bk['user_id']}",
        db=database,
    )
    return {
        "booking_id": booking_id,
        "status": "NO_SHOW",
        "released_book": released_book,
    }