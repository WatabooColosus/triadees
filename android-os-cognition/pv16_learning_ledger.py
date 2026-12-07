"""Isolated comparison ledger, not a production memory or authorization boundary."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from pv16_native_comparison import MODEL_SHA, evaluate, protocol
from teaching_receipt_candidate import digest

MAX_BYTES = 1024 * 1024
BACKEND = "llama.cpp-android-jni"


def _scope(profile: str, candidate: str) -> None:
    if any(not value.strip() or len(value) > 128 for value in (profile, candidate)):
        raise ValueError("invalid scope")


def _assessment(receipt: dict, anchor: str) -> dict:
    if digest(receipt) != anchor:
        raise ValueError("receipt anchor mismatch")
    if (
        receipt.get("model_sha256") != MODEL_SHA
        or receipt.get("backend") != BACKEND
        or receipt.get("protocol_sha256") != digest(protocol())
    ):
        raise ValueError("comparison identity mismatch")
    rows = receipt.get("rows")
    if not isinstance(rows, list):
        raise TypeError("missing receipt rows")
    report = evaluate(rows)
    return {
        "assessment": report,
        "formadora": "offline_recomputed",
        "central": "not_authorized",
        "cristal": "not_promoted",
        "learning_admitted": False,
        "production_activated": False,
        "capture_authenticated": False,
    }


def record(
    db: Path, *, profile: str, candidate: str, receipt: dict, expected_anchor: str
) -> str:
    """Store a complete comparison once, retaining negative results as evidence."""
    _scope(profile, candidate)
    _assessment(receipt, expected_anchor)
    envelope = {
        "profile": profile,
        "candidate": candidate,
        "receipt": receipt,
        "receipt_anchor": expected_anchor,
    }
    raw = json.dumps(envelope, ensure_ascii=False, sort_keys=True, allow_nan=False)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("receipt exceeds budget")
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS pv16_comparisons (
            profile TEXT NOT NULL, candidate TEXT NOT NULL, envelope TEXT NOT NULL,
            PRIMARY KEY(profile, candidate))"""
        )
        conn.execute(
            "INSERT INTO pv16_comparisons VALUES (?, ?, ?)", (profile, candidate, raw)
        )
    return digest(envelope)


def recover(
    db: Path, *, profile: str, candidate: str, expected_envelope_anchor: str
) -> dict:
    """Recover by scoped read-only query and independently recompute assessment."""
    _scope(profile, candidate)
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        row = conn.execute(
            """SELECT envelope FROM pv16_comparisons
            WHERE profile = ? AND candidate = ?
            AND length(CAST(envelope AS BLOB)) <= ?""",
            (profile, candidate, MAX_BYTES),
        ).fetchone()
    if row is None:
        raise ValueError("missing, foreign or oversized receipt")
    envelope = json.loads(row[0])
    if (
        envelope.get("profile") != profile
        or envelope.get("candidate") != candidate
        or digest(envelope) != expected_envelope_anchor
    ):
        raise ValueError("envelope scope or anchor mismatch")
    return _assessment(envelope["receipt"], envelope["receipt_anchor"])
