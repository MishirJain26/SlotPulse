from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from db.client import get_db

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET"])
def login_view():
    if session.get("user_id"):
        return redirect(url_for("slots.calendar_view"))
    return render_template("auth_login.html")


@auth_bp.route("/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    return redirect(url_for("auth.login_view"))


@auth_bp.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "MISSING_CREDENTIALS", "message": "Email and password are required."}), 400

    db = get_db()
    user = db.users.find_one({"email": email})
    if not user or not check_password_hash(user.get("password_hash", ""), password):
        return jsonify({"error": "INVALID_CREDENTIALS", "message": "Invalid email or password."}), 401

    session["user_id"] = str(user["_id"])
    session["roll_id"] = user.get("roll_id")
    session["role"] = (user.get("role") or "student").strip().lower()

    return jsonify({
        "user_id": session["user_id"],
        "roll_id": session["roll_id"],
        "role": session["role"],
        "redirect": url_for("slots.calendar_view"),
    }), 200