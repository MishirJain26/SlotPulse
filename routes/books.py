from functools import wraps

from flask import Blueprint, jsonify, request, session

from services.book_service import (
    BookServiceError,
    assign_book_to_booking,
    list_books,
    release_book_for_booking,
)
from services.recommender_service import recommend_books

# Use Track A's login_required decorator; fail-closed fallback if scaffold is still empty
try:
    from utils.decorators import login_required
except ImportError:
    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return jsonify({"error": "Authentication required."}), 401
            return view(*args, **kwargs)
        return wrapper

books_bp = Blueprint("books", __name__)


def _serialize_book(book: dict) -> dict:
    out = dict(book)
    if "_id" in out:
        out["_id"] = str(out["_id"])
    return out


@books_bp.get("/api/books")
def get_books_catalog():
    subject = request.args.get("subject", "").strip() or None
    available_only = request.args.get("available_only", "").lower() in ("1", "true", "yes")
    books = [_serialize_book(b) for b in list_books(subject=subject, available_only=available_only)]
    return jsonify({"books": books, "count": len(books)}), 200


@books_bp.get("/api/books/recommend")
def get_book_recommendations():
    subject = request.args.get("subject", "").strip()
    purpose = request.args.get("purpose", "study").strip()
    query = request.args.get("q", "").strip()

    books = [_serialize_book(b) for b in list_books()]
    result = recommend_books(
        books,
        subject=subject,
        purpose=purpose,
        query=query,
    )
    recs = [_serialize_book(r) for r in result.get("recommendations", [])]
    return jsonify({
        "mode": result.get("mode", "local"),
        "recommendations": recs,
    }), 200


@books_bp.post("/api/bookings/<booking_id>/book")
@login_required
def assign_reference_book(booking_id: str):
    data = request.get_json(silent=True) or {}
    book_id = str(data.get("book_id", "")).strip()
    if not book_id:
        return jsonify({"error": "book_id is required."}), 400

    try:
        updated = assign_book_to_booking(
            booking_id=booking_id,
            book_id=book_id,
            user_id=session["user_id"],
        )
        return jsonify(updated), 200
    except BookServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@books_bp.delete("/api/bookings/<booking_id>/book")
@login_required
def remove_reference_book(booking_id: str):
    try:
        result = release_book_for_booking(
            booking_id=booking_id,
            user_id=session["user_id"],
        )
        return jsonify(result), 200
    except BookServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code