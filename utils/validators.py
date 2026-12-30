import re
from datetime import datetime, timedelta
<<<<<<< Updated upstream

MIN_HOUR = 8
MAX_HOUR = 19

ALLOWED_PURPOSES = {
    "study",
    "project",
    "meeting",
    "exam_prep",
    "workshop",
    "research",
}

EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
CODE_PATTERN = re.compile(r"^[A-Za-z0-9]{8}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_date(date_str: str, max_days_ahead: int = 14) -> tuple[bool, str]:
    if not isinstance(date_str, str) or not DATE_PATTERN.match(date_str):
        return False, "Date must be in YYYY-MM-DD format."

    try:
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return False, "Invalid calendar date."

    today = datetime.now().date()
    max_date = today + timedelta(days=max_days_ahead)

    if target_date < today:
        return False, "Cannot book a date in the past."
    if target_date > max_date:
        return False, f"Date must be within {max_days_ahead} days from today."

    return True, ""


def validate_hour(hour: int) -> tuple[bool, str]:
    if not isinstance(hour, int) or isinstance(hour, bool):
        return False, "Hour must be an integer."
    if not (MIN_HOUR <= hour <= MAX_HOUR):
        return False, f"Hour must be between {MIN_HOUR} and {MAX_HOUR}."
    return True, ""


def validate_purpose(purpose: str) -> tuple[bool, str]:
    if not isinstance(purpose, str):
        return False, "Purpose must be a string."
    cleaned = purpose.strip().lower()
    if cleaned not in ALLOWED_PURPOSES:
        allowed = ", ".join(sorted(ALLOWED_PURPOSES))
        return False, f"Purpose must be one of: {allowed}."
    return True, ""


def validate_email(email: str) -> bool:
    if not isinstance(email, str):
        return False
    return bool(EMAIL_PATTERN.match(email.strip()))


def validate_backup_code(code: str) -> bool:
    if not isinstance(code, str):
        return False
    return bool(CODE_PATTERN.match(code.strip()))
=======
>>>>>>> Stashed changes

MIN_HOUR = 8
MAX_HOUR = 19

ALLOWED_PURPOSES = {
    "study",
    "project",
    "meeting",
    "exam_prep",
    "workshop",
    "research",
}

EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
CODE_PATTERN = re.compile(r"^[A-Za-z0-9]{8}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_date(date_str: str, max_days_ahead: int = 14) -> tuple[bool, str]:
    if not isinstance(date_str, str) or not DATE_PATTERN.match(date_str):
        return False, "Date must be in YYYY-MM-DD format."

    try:
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return False, "Invalid calendar date."

    today = datetime.now().date()
    max_date = today + timedelta(days=max_days_ahead)

    if target_date < today:
        return False, "Cannot book a date in the past."
    if target_date > max_date:
        return False, f"Date must be within {max_days_ahead} days from today."

    return True, ""


def validate_hour(hour: int) -> tuple[bool, str]:
    if not isinstance(hour, int) or isinstance(hour, bool):
        return False, "Hour must be an integer."
    if not (MIN_HOUR <= hour <= MAX_HOUR):
        return False, f"Hour must be between {MIN_HOUR} and {MAX_HOUR}."
    return True, ""


def validate_purpose(purpose: str) -> tuple[bool, str]:
    if not isinstance(purpose, str):
        return False, "Purpose must be a string."
    cleaned = purpose.strip().lower()
    if cleaned not in ALLOWED_PURPOSES:
        allowed = ", ".join(sorted(ALLOWED_PURPOSES))
        return False, f"Purpose must be one of: {allowed}."
    return True, ""


def validate_email(email: str) -> bool:
    if not isinstance(email, str):
        return False
    return bool(EMAIL_PATTERN.match(email.strip()))


def validate_backup_code(code: str) -> bool:
    if not isinstance(code, str):
        return False
    return bool(CODE_PATTERN.match(code.strip()))
