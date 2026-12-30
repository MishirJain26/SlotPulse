<<<<<<< Updated upstream
from datetime import datetime

# 4-factor fairness weights (must sum to 1.00)
W_FAIRNESS = 0.40      # F: fewer recent bookings = higher score
W_URGENCY = 0.30       # U: how soon the slot is / exam urgency
W_RELIABILITY = 0.20   # R: past check-in reliability
W_WAIT = 0.10          # W: how long the user has waited


def compute_waitlist_score(
    fairness: float,
    urgency: float,
    reliability: float,
    wait_time: float,
) -> float:
    """
    Computes the 4-factor waitlist priority score (0 to 100 scale):
    Score = 0.40*F + 0.30*U + 0.20*R + 0.10*W
    """
    score = (
        W_FAIRNESS * fairness
        + W_URGENCY * urgency
        + W_RELIABILITY * reliability
        + W_WAIT * wait_time
    )
    return round(score, 2)


def rank_waitlist(entries: list[dict]) -> list[dict]:
    """
    Ranks waitlist entries deterministically:
    1. Highest score first (-score)
    2. Earliest joined timestamp as tie-breaker (created_at ascending)
    3. User ID as final deterministic tie-breaker
    """
    for entry in entries:
        entry["score"] = compute_waitlist_score(
            entry["fairness"],
            entry["urgency"],
            entry["reliability"],
            entry["wait_time"],
        )

    def sort_key(e: dict):
        ts = e.get("created_at")
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        return (-e["score"], ts, str(e.get("user_id", "")))

    return sorted(entries, key=sort_key)
=======
from datetime import datetime

# 4-factor fairness weights (must sum to 1.00)
W_FAIRNESS = 0.40      # F: fewer recent bookings = higher score
W_URGENCY = 0.30       # U: how soon the slot is / exam urgency
W_RELIABILITY = 0.20   # R: past check-in reliability
W_WAIT = 0.10          # W: how long the user has waited


def compute_waitlist_score(
    fairness: float,
    urgency: float,
    reliability: float,
    wait_time: float,
) -> float:
    """
    Computes the 4-factor waitlist priority score (0 to 100 scale):
    Score = 0.40*F + 0.30*U + 0.20*R + 0.10*W
    """
    score = (
        W_FAIRNESS * fairness
        + W_URGENCY * urgency
        + W_RELIABILITY * reliability
        + W_WAIT * wait_time
    )
    return round(score, 2)


def rank_waitlist(entries: list[dict]) -> list[dict]:
    """
    Ranks waitlist entries deterministically:
    1. Highest score first (-score)
    2. Earliest joined timestamp as tie-breaker (created_at ascending)
    3. User ID as final deterministic tie-breaker
    """
    for entry in entries:
        entry["score"] = compute_waitlist_score(
            entry["fairness"],
            entry["urgency"],
            entry["reliability"],
            entry["wait_time"],
        )

    def sort_key(e: dict):
        ts = e.get("created_at")
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        return (-e["score"], ts, str(e.get("user_id", "")))

    return sorted(entries, key=sort_key)
>>>>>>> Stashed changes
