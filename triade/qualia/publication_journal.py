"""Opt-in, durable candidate publication journal; not a task dispatcher."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from triade.db import sqlite3

from .qualia_packet import QualiaPacket

MAX_BYTES = 262144


def _encode(value: dict[str, Any]) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def record_publication(
    conn: sqlite3.Connection,
    packet: QualiaPacket,
    candidate: dict[str, Any] | None,
) -> None:
    """Append a complete snapshot and optional learning intent in the caller transaction."""
    if not conn.in_transaction:
        raise ValueError("owned transaction required")
    experience_id = packet.experience.get("id")
    if not isinstance(experience_id, str) or not experience_id:
        raise ValueError("experience identity required")
    if packet.experience.get("run_id") != packet.run_id:
        raise ValueError("foreign experience")
    if (
        candidate is not None
        and candidate.get("source_ref") != f"qualia:{experience_id}"
    ):
        raise ValueError("foreign candidate")
    payload = _encode({"packet": packet.to_dict(), "learning_intent": candidate})
    if len(payload.encode("utf-8")) > MAX_BYTES:
        raise ValueError("publication exceeds budget")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS qualia_candidate_publications (
        packet_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, experience_id TEXT NOT NULL,
        payload TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
        UNIQUE(run_id, experience_id))"""
    )
    conn.execute(
        """INSERT INTO qualia_candidate_publications
        (packet_id, run_id, experience_id, payload, payload_sha256)
        VALUES (?, ?, ?, ?, ?)""",
        (packet.id, packet.run_id, experience_id, payload, _hash(payload)),
    )


def recover_publications(
    db_path: Path, *, run_id: str, limit: int = 20
) -> list[dict[str, Any]]:
    """Read candidate snapshots, never dispatch learning or grant authorization."""
    if not run_id.strip() or not 1 <= limit <= 50:
        raise ValueError("invalid recovery scope or limit")
    uri = db_path.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='qualia_candidate_publications'"
        ).fetchone()
        if not exists:
            return []
        rows = conn.execute(
            """SELECT j.packet_id, j.experience_id,
            CASE WHEN length(CAST(j.payload AS BLOB)) <= ?
            THEN j.payload ELSE NULL END, j.payload_sha256,
            a.run_id, a.chain_id
            FROM qualia_candidate_publications j
            LEFT JOIN experience_continuity a ON a.packet_id = j.packet_id
            WHERE j.run_id = ? ORDER BY j.rowid DESC LIMIT ?""",
            (MAX_BYTES, run_id, limit),
        ).fetchall()
    result = []
    for packet_id, experience_id, raw, checksum, anchor_run, chain_id in rows:
        if raw is None or _hash(raw) != checksum or anchor_run != run_id:
            raise ValueError("publication integrity or anchor mismatch")
        payload = json.loads(raw)
        packet = payload["packet"]
        if (
            packet["id"] != packet_id
            or packet["run_id"] != run_id
            or packet["experience"]["id"] != experience_id
            or packet["experience"]["run_id"] != run_id
            or packet["continuity"]["chain_id"] != chain_id
        ):
            raise ValueError("publication identity mismatch")
        result.append(
            {
                **payload,
                "payload_sha256": checksum,
                "status": "candidate_for_review",
                "execution_authorized": False,
                "promotion_allowed": False,
            }
        )
    return result
