from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database


def ensure_indexes(db: Database) -> None:
    """Create required indexes for all 6 SlotPulse collections."""
    # users
    db.users.create_index([("roll_id", ASCENDING)], unique=True, name="uniq_users_roll_id")
    db.users.create_index(
        [("email", ASCENDING)],
        unique=True,
        sparse=True,
        name="uniq_users_email",
    )

    # resources
    db.resources.create_index(
        [("resource_code", ASCENDING)],
        unique=True,
        name="uniq_resources_code",
    )

    # bookings: atomic guard against concurrent CONFIRMED double-bookings
    db.bookings.create_index(
        [
            ("resource_code", ASCENDING),
            ("slot_date", ASCENDING),
            ("slot_hour", ASCENDING),
        ],
        unique=True,
        partialFilterExpression={"status": "CONFIRMED"},
        name="uniq_confirmed_resource_slot",
    )
    db.bookings.create_index(
        [("user_id", ASCENDING), ("status", ASCENDING)],
        name="idx_bookings_user_status",
    )
    db.bookings.create_index(
        [("status", ASCENDING), ("slot_date", ASCENDING), ("slot_hour", ASCENDING)],
        name="idx_bookings_status_slot",
    )

    # waitlist: prevent duplicate active queue entries (R08) + fast scoring lookups
    db.waitlist.create_index(
        [
            ("user_id", ASCENDING),
            ("resource_code", ASCENDING),
            ("slot_date", ASCENDING),
            ("slot_hour", ASCENDING),
        ],
        unique=True,
        partialFilterExpression={"status": "WAITING"},
        name="uniq_active_waitlist_user_slot",
    )
    db.waitlist.create_index(
        [
            ("resource_code", ASCENDING),
            ("slot_date", ASCENDING),
            ("slot_hour", ASCENDING),
            ("status", ASCENDING),
            ("score", DESCENDING),
            ("joined_at", ASCENDING),
        ],
        name="idx_waitlist_queue_ranking",
    )

    # check_ins: at most one check-in per booking (replay guard)
    db.check_ins.create_index(
        [("booking_id", ASCENDING)],
        unique=True,
        name="uniq_checkins_booking_id",
    )

    # audit_logs: immutable compliance & dispute trail
    db.audit_logs.create_index(
        [("created_at", DESCENDING)],
        name="idx_audit_created_desc",
    )
    db.audit_logs.create_index(
        [("actor_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_actor_created",
    )