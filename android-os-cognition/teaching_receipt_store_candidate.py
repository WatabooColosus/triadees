"""Isolated educational receipt storage; not an authorization boundary."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from teaching_receipt_candidate import digest, evaluate

MAX_BYTES = 1024 * 1024


def _scope(profile: str, candidate: str) -> None:
    if any(not value.strip() or len(value) > 128 for value in (profile, candidate)):
        raise ValueError("invalid scope")


def save_receipt(
    db: Path, *, profile: str, candidate: str, receipt: dict[str, Any], model_sha: str
) -> str:
    """Append once to a dedicated synthetic database; return external anchor."""
    _scope(profile, candidate)
    evaluate(receipt, expected_digest=digest(receipt), expected_model_sha=model_sha)
    envelope = {"profile": profile, "candidate": candidate, "receipt": receipt}
    raw = json.dumps(envelope, ensure_ascii=False, sort_keys=True, allow_nan=False)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("receipt exceeds budget")
    anchor = digest(envelope)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS synthetic_teaching_receipts (
            profile TEXT NOT NULL, candidate TEXT NOT NULL, envelope TEXT NOT NULL,
            PRIMARY KEY(profile, candidate))"""
        )
        conn.execute(
            "INSERT INTO synthetic_teaching_receipts VALUES (?, ?, ?)",
            (profile, candidate, raw),
        )
    return anchor


def reopen_receipt(
    db: Path,
    *,
    profile: str,
    candidate: str,
    expected_anchor: str,
    model_sha: str,
) -> dict[str, Any]:
    """Recompute from a read-only snapshot and an externally retained anchor."""
    _scope(profile, candidate)
    uri = db.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        row = conn.execute(
            """SELECT envelope FROM synthetic_teaching_receipts
            WHERE profile = ? AND candidate = ?
            AND length(CAST(envelope AS BLOB)) <= ?""",
            (profile, candidate, MAX_BYTES),
        ).fetchone()
    if row is None:
        raise ValueError("missing, foreign or oversized receipt")
    envelope = json.loads(row[0])
    if (
        envelope["profile"] != profile
        or envelope["candidate"] != candidate
        or digest(envelope) != expected_anchor
    ):
        raise ValueError("receipt scope or anchor mismatch")
    receipt = envelope["receipt"]
    return evaluate(
        receipt, expected_digest=digest(receipt), expected_model_sha=model_sha
    )
