import re

try:
    from pymongo import ReturnDocument

    _RETURN_AFTER = ReturnDocument.AFTER
except ImportError:
    _RETURN_AFTER = True


class BookServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _resolve_db(db=None):
    if db is not None:
        return db
    from db.client import get_db

    return get_db()


def list_books(subject: str | None = None, available_only: bool = False, db=None) -> list[dict]:
    database = _resolve_db(db)
    query: dict = {}
    if subject:
        query["subject"] = {"$regex": f"^{re.escape(subject.strip())}$", "$options": "i"}
    if available_only:
        query["available_copies"] = {"$gt": 0}
    return list(database.books.find(query))


def get_book(book_id: str, db=None) -> dict | None:
    database = _resolve_db(db)
    return database.books.find_one({"_id": book_id})


def reserve_book_copy(book_id: str, db=None) -> dict:
    database = _resolve_db(db)
    updated = database.books.find_one_and_update(
        {"_id": book_id, "available_copies": {"$gt": 0}},
        {"$inc": {"available_copies": -1, "loan_count": 1}},
        return_document=_RETURN_AFTER,
    )
    if updated is not None:
        return updated

    exists = database.books.find_one({"_id": book_id})
    if exists is None:
        raise BookServiceError("Reference book not found.", status_code=404)
    raise BookServiceError("No copies available for this book.", status_code=409)


def release_book_copy(book_id: str, db=None) -> None:
    if not book_id:
        return
    database = _resolve_db(db)
    database.books.update_one(
        {"_id": book_id, "$expr": {"$lt": ["$available_copies", "$total_copies"]}},
        {"$inc": {"available_copies": 1}},
    )


def assign_book_to_booking(
    booking_id: str,
    book_id: str,
    user_id: str | None = None,
    db=None,
) -> dict:
    database = _resolve_db(db)
    booking_query = {"_id": booking_id}
    if user_id is not None:
        booking_query["user_id"] = user_id

    booking = database.bookings.find_one(booking_query)
    if booking is None:
        raise BookServiceError("Booking not found.", status_code=404)

    old_book_id = booking.get("assigned_book_id")
    if old_book_id == book_id:
        return {
            "booking_id": booking_id,
            "assigned_book_id": old_book_id,
            "assigned_book_title": booking.get("assigned_book_title"),
        }

    reserved = reserve_book_copy(book_id, db=database)
    title = reserved.get("title", "")

    res = database.bookings.update_one(
        booking_query,
        {"$set": {"assigned_book_id": book_id, "assigned_book_title": title}},
    )
    if getattr(res, "matched_count", 0) == 0:
        release_book_copy(book_id, db=database)
        raise BookServiceError("Booking not found.", status_code=404)

    if old_book_id:
        release_book_copy(old_book_id, db=database)

    return {
        "booking_id": booking_id,
        "assigned_book_id": book_id,
        "assigned_book_title": title,
    }


def release_book_for_booking(
    booking_id: str,
    user_id: str | None = None,
    db=None,
) -> dict:
    database = _resolve_db(db)
    booking_query = {"_id": booking_id}
    if user_id is not None:
        booking_query["user_id"] = user_id

    booking = database.bookings.find_one(booking_query)
    if not booking or not booking.get("assigned_book_id"):
        return {"released": False, "booking_id": booking_id, "book_id": None}

    old_book_id = booking["assigned_book_id"]
    clear_query = dict(booking_query)
    clear_query["assigned_book_id"] = old_book_id

    res = database.bookings.update_one(
        clear_query,
        {"$set": {"assigned_book_id": None, "assigned_book_title": None}},
    )
    if getattr(res, "modified_count", 0) == 1:
        release_book_copy(old_book_id, db=database)
        return {"released": True, "booking_id": booking_id, "book_id": old_book_id}

    return {"released": False, "booking_id": booking_id, "book_id": None}