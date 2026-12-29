from datetime import date
from flask import Blueprint, jsonify, render_template, request
from config import Config
from db.client import get_db
from utils.decorators import login_required

slots_bp = Blueprint("slots", __name__)


@slots_bp.route("/calendar", methods=["GET"])
@login_required
def calendar_view():
    return render_template("calendar.html")


@slots_bp.route("/api/slots", methods=["GET"])
@login_required
def api_get_slots():
    slot_date = (request.args.get("date") or date.today().isoformat()).strip()
    category = (request.args.get("category") or "ALL").strip()

    db = get_db()
    resource_query = {}
    if category and category.upper() != "ALL":
        resource_query["category"] = category

    resources = list(db.resources.find(resource_query, {"_id": 0}))
    bookings = list(db.bookings.find(
        {"slot_date": slot_date, "status": "CONFIRMED"},
        {"_id": 0, "resource_code": 1, "slot_hour": 1, "status": 1},
    ))

    booked_keys = {(b.get("resource_code"), b.get("slot_hour")) for b in bookings}
    start_hour = getattr(Config, "BOOKING_START_HOUR", 8)
    end_hour = getattr(Config, "BOOKING_END_HOUR", 20)
    hours = list(range(start_hour, end_hour))

    slots = []
    for res in resources:
        code = res.get("resource_code")
        for hr in hours:
            status = "MAINTENANCE" if not res.get("is_active", True) else (
                "BOOKED" if (code, hr) in booked_keys else "AVAILABLE"
            )
            slots.append({
                "resource_code": code,
                "slot_date": slot_date,
                "slot_hour": hr,
                "status": status,
            })

    return jsonify({"date": slot_date, "category": category, "resources": resources, "slots": slots}), 200