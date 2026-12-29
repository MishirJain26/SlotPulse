from functools import wraps
from flask import flash, jsonify, redirect, request, session, url_for


def _is_api_request() -> bool:
    if request.path.startswith("/api/"):
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return best == "application/json"


def _unauthorized_response():
    if _is_api_request():
        return jsonify({"error": "AUTHENTICATION_REQUIRED", "message": "Login required."}), 401
    flash("Please sign in to continue.", "warning")
    return redirect(url_for("auth.login_view"))


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return _unauthorized_response()
        return view_func(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    normalized_roles = {role.strip().lower() for role in allowed_roles if role}

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            current_role = (session.get("role") or "").strip().lower()
            if current_role not in normalized_roles:
                if _is_api_request():
                    return jsonify({"error": "FORBIDDEN", "message": "Insufficient permissions."}), 403
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("slots.calendar_view"))

            return view_func(*args, **kwargs)

        return wrapped

    return decorator