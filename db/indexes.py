from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database


def ensure_indexes(db: Database) -> None:
    """Create required indexes for all 6 SlotPulse collections."""
    # users
    db.users.create_index([("email", ASCENDING)], unique=True)

    # resources
    db.resources.create_index([("code", ASCENDING)], unique=True)

    # bookings: prevent double-booking the same resource/slot while CONFIRMED
    db.bookings.create_index(
        [("resource_id", ASCENDING), ("start_time", ASCENDING)],
        unique=True,
        partialFilterExpression={"status": "CONFIRMED"},
        name="uniq_confirmed_resource_slot",
    )
    db.bookings.create_index([("user_id", ASCENDING), ("status", ASCENDING)])

    # waitlist
    db.waitlist.create_index(
        [("resource_id", ASCENDING), ("start_time", ASCENDING), ("score", DESCENDING)]
    )

    # check_ins
    db.check_ins.create_index([("booking_id", ASCENDING)], unique=True)

    # audit_logs
    db.audit_logs.create_index([("created_at", DESCENDING)])