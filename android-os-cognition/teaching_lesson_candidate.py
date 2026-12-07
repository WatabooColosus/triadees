"""Recover isolated lesson context without exposing held-out answers."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from teaching_receipt_candidate import digest


def _validate(profile: str, candidate: str, protocol_sha: str) -> None:
    if any(not item.strip() or len(item) > 128 for item in (profile, candidate)):
        raise ValueError("invalid scope")
    if len(protocol_sha) != 64 or any(
        c not in "0123456789abcdef" for c in protocol_sha
    ):
        raise ValueError("invalid protocol digest")


def save_lesson(
    db: Path,
    *,
    profile: str,
    candidate: str,
    protocol_sha: str,
    lesson: str,
    irrelevant: str,
) -> str:
    """Store only context, not questions or answers; caller retains the anchor."""
    _validate(profile, candidate, protocol_sha)
    if any(not text.strip() or len(text) > 4096 for text in (lesson, irrelevant)):
        raise ValueError("invalid lesson budget")
    if lesson == irrelevant:
        raise ValueError("control must differ from lesson")
    envelope = {
        "profile": profile,
        "candidate": candidate,
        "protocol_sha": protocol_sha,
        "lesson": lesson,
        "irrelevant": irrelevant,
    }
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS synthetic_lessons (
            profile TEXT NOT NULL, candidate TEXT NOT NULL, envelope TEXT NOT NULL,
            PRIMARY KEY(profile, candidate))"""
        )
        conn.execute(
            "INSERT INTO synthetic_lessons VALUES (?, ?, ?)",
            (profile, candidate, json.dumps(envelope, ensure_ascii=False)),
        )
    return digest(envelope)


def recover_context(
    db: Path,
    *,
    profile: str,
    candidate: str,
    protocol_sha: str,
    expected_anchor: str,
    condition: str,
) -> str:
    """Return only the selected context. This is not access control."""
    _validate(profile, candidate, protocol_sha)
    if condition == "baseline":
        return ""
    if condition not in {"lesson", "irrelevant"}:
        raise ValueError("unknown condition")
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        row = conn.execute(
            """SELECT envelope FROM synthetic_lessons
            WHERE profile = ? AND candidate = ?
            AND length(CAST(envelope AS BLOB)) <= 65536""",
            (profile, candidate),
        ).fetchone()
    if row is None:
        raise ValueError("missing or foreign lesson")
    data = json.loads(row[0])
    if (
        data["profile"] != profile
        or data["candidate"] != candidate
        or data["protocol_sha"] != protocol_sha
        or digest(data) != expected_anchor
    ):
        raise ValueError("lesson anchor mismatch")
    return str(data[condition])
