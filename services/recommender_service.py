import json
import os
import re
import urllib.error
import urllib.request

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TIMEOUT_SECONDS = 4

_STOP_WORDS = {
    "a", "an", "and", "are", "for", "have", "i", "in", "is", "my",
    "of", "on", "or", "the", "to", "with",
}

_PURPOSE_ALIASES = {
    "exam_prep": {"exam_prep", "exam_lab", "exam"},
    "exam_lab": {"exam_prep", "exam_lab", "exam"},
    "project": {"project", "project_viva", "viva"},
    "project_viva": {"project", "project_viva", "viva"},
    "study": {"study", "self_study"},
    "self_study": {"study", "self_study"},
    "research": {"research", "assignment"},
    "assignment": {"assignment", "research"},
    "meeting": {"meeting", "group_study"},
    "workshop": {"workshop", "lab"},
}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 1 and w not in _STOP_WORDS}


def _format_candidate(book: dict, score: float, reason: str) -> dict:
    return {
        "_id": str(book.get("_id", "")),
        "title": book.get("title", ""),
        "author": book.get("author", ""),
        "subject": book.get("subject", ""),
        "tags": list(book.get("tags") or []),
        "available_copies": int(book.get("available_copies", 0)),
        "total_copies": int(book.get("total_copies", 0)),
        "loan_count": int(book.get("loan_count", 0)),
        "cover_color": book.get("cover_color", "#0F766E"),
        "score": round(score, 2),
        "reason": reason,
    }


def score_book_local(
    book: dict,
    subject: str = "",
    purpose: str = "",
    query: str = "",
) -> tuple[float, str]:
    score = 0.0
    reasons: list[str] = []

    target_subject = (subject or "").strip().lower()
    book_subject = str(book.get("subject", "")).strip()
    if target_subject and book_subject.lower() == target_subject:
        score += 40.0
        reasons.append(f"Matches {book_subject}")

    norm_purpose = (purpose or "").strip().lower()
    if norm_purpose:
        accepted = _PURPOSE_ALIASES.get(norm_purpose, {norm_purpose})
        book_purposes = {str(p).strip().lower() for p in (book.get("purpose_fit") or [])}
        if accepted & book_purposes:
            score += 20.0
            reasons.append(f"Fits {purpose.strip()}")

    query_tokens = _tokenize(query)
    if query_tokens:
        haystack_parts = [
            str(book.get("title", "")),
            str(book.get("author", "")),
            book_subject,
            " ".join(str(t) for t in (book.get("tags") or [])),
        ]
        book_tokens = _tokenize(" ".join(haystack_parts))
        matched = sorted(query_tokens & book_tokens)
        if matched:
            score += min(len(matched) * 12.0, 36.0)
            reasons.append(f"Keyword match: {', '.join(matched[:3])}")

    loan_count = int(book.get("loan_count", 0) or 0)
    score += min(loan_count * 0.5, 4.0)

    if not reasons:
        reasons.append("Popular available reference book")

    return round(score, 2), " • ".join(reasons)


def _rerank_with_gemini(
    candidates: list[dict],
    subject: str,
    purpose: str,
    query: str,
    top_k: int,
) -> list[dict] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not candidates:
        return None

    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    try:
        timeout = float(os.getenv("AI_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    except ValueError:
        timeout = float(DEFAULT_TIMEOUT_SECONDS)

    shortlist = [
        {
            "id": c["_id"],
            "title": c["title"],
            "subject": c["subject"],
            "tags": c["tags"],
        }
        for c in candidates[:8]
    ]
    prompt = (
        "You are picking reference books for a college student study slot.\n"
        f"Subject: {subject or 'Any'}\n"
        f"Purpose: {purpose or 'General study'}\n"
        f"Study goal: {query or 'None'}\n"
        f"Candidates: {json.dumps(shortlist)}\n"
        f"Return ONLY a JSON array of up to {top_k} objects like "
        '[{"id": "<candidate id>", "reason": "<one short sentence>"}] '
        "ordered best first. Use only IDs from Candidates."
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        text = raw["candidates"][0]["content"]["parts"][0]["text"].strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        parsed = json.loads(text)
        if not isinstance(parsed, list):
            return None
    except (OSError, ValueError, KeyError, IndexError, TypeError, urllib.error.URLError):
        return None

    by_id = {c["_id"]: c for c in candidates}
    reranked: list[dict] = []
    seen: set[str] = set()

    for item in parsed:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id", ""))
        if cid in by_id and cid not in seen:
            pick = dict(by_id[cid])
            ai_reason = str(item.get("reason", "")).strip()
            if ai_reason:
                pick["reason"] = ai_reason
            reranked.append(pick)
            seen.add(cid)
            if len(reranked) >= top_k:
                break

    if not reranked:
        return None

    for c in candidates:
        if len(reranked) >= top_k:
            break
        if c["_id"] not in seen:
            reranked.append(c)
            seen.add(c["_id"])

    return reranked


def recommend_books(
    books: list[dict],
    subject: str = "",
    purpose: str = "",
    query: str = "",
    top_k: int = 3,
    use_ai: bool = True,
) -> dict:
    available = [b for b in (books or []) if int(b.get("available_copies", 0) or 0) > 0]

    scored: list[dict] = []
    for book in available:
        score, reason = score_book_local(book, subject=subject, purpose=purpose, query=query)
        scored.append(_format_candidate(book, score, reason))

    scored.sort(
        key=lambda x: (-x["score"], -x["available_copies"], x["title"].lower(), x["_id"])
    )

    mode = "local"
    picks = scored[:top_k]

    if use_ai and scored:
        ai_picks = _rerank_with_gemini(scored, subject, purpose, query, top_k)
        if ai_picks:
            picks = ai_picks
            mode = "ai"

    return {
        "mode": mode,
        "subject": subject,
        "purpose": purpose,
        "query": query,
        "recommendations": picks,
    }