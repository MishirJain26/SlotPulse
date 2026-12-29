from functools import wraps
from flask import flash, jsonify, redirect, request, session, url_for


def _is_api_request() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            if _is_api_request():
                return jsonify({"error": "AUTHENTICATION_REQUIRED", "message": "Login required."}), 401
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login_view"))
        return view_func(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    normalized_roles = {role.lower() for role in allowed_roles}

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                if _is_api_request():
                    return jsonify({"error": "AUTHENTICATION_REQUIRED", "message": "Login required."}), 401
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login_view"))

            current_role = (session.get("role") or "").lower()
            if current_role not in normalized_roles:
                if _is_api_request():
                    return jsonify({"error": "FORBIDDEN", "message": "Insufficient permissions."}), 403
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("slots.calendar_view"))

            return view_func(*args, **kwargs)

        return wrapped

    return decorator
