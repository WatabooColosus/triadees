"""Read-only temporal eligibility for educational evidence, not external truth."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

from triade.db import sqlite3
from triade.memory.semantic_store import SemanticMemoryStore

REVIEW_WINDOW = timedelta(days=30)
_ELIGIBLE = {"internally_checked", "validated_in_runs", "consolidated"}


def review_prepared_age(
    created_at: str | None, *, now: datetime | None = None
) -> dict[str, Any]:
    """Expire laboratory preparation, not the underlying factual assertion."""
    current = now if now is not None else datetime.now(UTC)
    result: dict[str, Any] = {
        "state": "unknown",
        "scope": "prepared_lesson_age",
        "review_window_days": REVIEW_WINDOW.days,
        "external_freshness_verified": False,
        "promotion_allowed": False,
    }
    if not created_at or current.tzinfo is None:
        return result
    try:
        created = datetime.fromisoformat(created_at)
        if created.tzinfo is None:
            return result
        age = current - created
        if age < timedelta(0):
            return result
    except (ValueError, TypeError, OverflowError):
        return result
    return {
        **result,
        "state": "review_due" if age >= REVIEW_WINDOW else "within_review_window",
        "prepared_at": created.isoformat(),
        "age_seconds": int(age.total_seconds()),
    }


def review_material_lifecycle(
    conn: sqlite3.Connection,
    *,
    content: str,
    domain: str,
    source_ref: str,
    status: str,
) -> dict[str, Any]:
    """Consult existing candidate and semantic statuses without changing them."""
    result: dict[str, Any] = {
        "state": "unknown",
        "semantic_document_id": None,
        "external_freshness_verified": False,
        "promotion_allowed": False,
    }
    if status == "rejected":
        return {**result, "state": "revoked_eligibility"}
    if status == "archived":
        return {**result, "state": "historical"}
    if status not in _ELIGIBLE:
        return result
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='semantic_documents'"
    ).fetchone()
    if table is None:
        return {**result, "state": "locally_eligible"}
    normalized = SemanticMemoryStore.normalize_content(content)
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    row = conn.execute(
        """SELECT document_id,status FROM semantic_documents
        WHERE content_hash=? AND content=? AND domain=? AND source_ref=?
        LIMIT 1""",
        (digest, content, domain, source_ref),
    ).fetchone()
    if row is None:
        return {**result, "state": "locally_eligible"}
    state = {
        "superseded": "superseded",
        "rejected": "revoked_eligibility",
    }.get(row[1], "locally_eligible")
    return {**result, "state": state, "semantic_document_id": row[0]}
