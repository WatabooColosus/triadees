"""Bounded, read-only historical experience comparison for Qualia."""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from triade.db import sqlite3

MAX_HISTORY = 16
MAX_TEXT = 8192


def _timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("experience timestamp requires timezone")
    return stamp


def _read_experience(
    conn: sqlite3.Connection, run_id: str, experience_id: str
) -> dict[str, Any]:
    row = conn.execute(
        """SELECT id, run_id, neuron_id, neuron_type, mission, source, source_type,
        created_at, observation, extracted_pattern, proposed_learning,
        evidence_refs_json FROM qualia_experiences
        WHERE id = ? AND run_id = ?
        AND length(coalesce(observation, '')) <= ?
        AND length(coalesce(extracted_pattern, '')) <= ?
        AND length(coalesce(proposed_learning, '')) <= ?
        AND length(coalesce(evidence_refs_json, '')) <= ?
        AND length(coalesce(mission, '')) <= ?
        AND length(coalesce(source, '')) <= ?
        AND length(coalesce(neuron_id, '')) <= ?
        AND length(coalesce(neuron_type, '')) <= ?
        AND length(coalesce(source_type, '')) <= ?
        AND length(coalesce(created_at, '')) <= 128""",
        (experience_id, run_id, *([MAX_TEXT] * 9)),
    ).fetchone()
    if row is None:
        raise ValueError("missing, foreign or oversized experience")
    return dict(row)


def _fingerprint(row: dict[str, Any]) -> str:
    content = [
        row.get("observation") or "",
        row.get("extracted_pattern") or "",
        row.get("proposed_learning") or "",
    ]
    serialized = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()


def _refs(row: dict[str, Any]) -> set[str]:
    try:
        refs = json.loads(row.get("evidence_refs_json") or "[]")
    except (TypeError, ValueError):
        return set()
    if not isinstance(refs, list) or any(
        not isinstance(ref, str) or not ref.strip() for ref in refs
    ):
        return set()
    return set(refs)


def contrast_history(
    db_path: str | Path,
    *,
    current_run_id: str,
    current_experience_id: str,
    history: list[tuple[str, str]],
) -> dict[str, Any]:
    """Compare explicitly selected stored experiences; never infer truth.

    Caller must authorize the database and every experience ID. Matching scope
    fields are a comparability check, not identity or authorization proof.
    """
    if not 1 <= len(history) <= MAX_HISTORY:
        raise ValueError("invalid history budget")
    pairs = [(current_run_id, current_experience_id), *history]
    if any(not part.strip() or len(part) > 256 for pair in pairs for part in pair):
        raise ValueError("invalid experience reference")
    if len(set(pairs)) != len(pairs):
        raise ValueError("duplicate or self comparison")
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
        current = _read_experience(conn, current_run_id, current_experience_id)
        stamp = _timestamp(current["created_at"])
        scope_fields = ("neuron_id", "neuron_type", "mission", "source", "source_type")
        if not current["mission"] or not current["source"]:
            raise ValueError("explicit mission and source required")
        scope = tuple(current[key] for key in scope_fields)
        current_hash = _fingerprint(current)
        current_refs = _refs(current)
        results = []
        for run_id, experience_id in sorted(history):
            previous = _read_experience(conn, run_id, experience_id)
            if tuple(previous[key] for key in scope_fields) != scope:
                raise ValueError("incomparable experience scope")
            if _timestamp(previous["created_at"]) >= stamp:
                raise ValueError("history must precede current experience")
            previous_hash = _fingerprint(previous)
            previous_refs = _refs(previous)
            results.append(
                {
                    "run_id": run_id,
                    "experience_id": experience_id,
                    "content_hash": previous_hash,
                    "comparison": (
                        "same_recorded_content"
                        if previous_hash == current_hash
                        else "changed_recorded_content"
                    ),
                    "shared_declared_refs": len(previous_refs & current_refs),
                    "new_declared_refs": len(current_refs - previous_refs),
                    "semantic_relation": "not_assessed",
                }
            )
    return {
        "run_id": current_run_id,
        "experience_id": current_experience_id,
        "content_hash": current_hash,
        "comparisons": results,
        "status": "candidate_for_review",
        "verified": False,
        "promotion_allowed": False,
    }
