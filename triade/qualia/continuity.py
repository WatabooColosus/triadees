"""Durable Qualia continuity. Candidate branch; no stable identity writes."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from triade.core.contracts import utc_now
from triade.db import sqlite3

from .contracts import new_qualia_id


@dataclass(slots=True)
class ExperienceAnchor:
    packet_id: str
    run_id: str
    chain_id: str
    parent_packet_id: str
    created_at: str
    depth: int = 0
    summary_hash: str = ""
    bridged_sessions: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ContinuityEngine:
    """An append-only chain with explicit parent identity and visible errors."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = str(db_path) if db_path else None
        self._anchors: dict[str, ExperienceAnchor] = {}
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS experience_continuity (
                    packet_id TEXT PRIMARY KEY, run_id TEXT NOT NULL,
                    chain_id TEXT NOT NULL, parent_packet_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, depth INTEGER NOT NULL,
                    summary_hash TEXT NOT NULL, bridged_sessions INTEGER NOT NULL)"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_experience_chain "
                    "ON experience_continuity(chain_id, depth)"
                )

    def shares_database(self, db_path: Path) -> bool:
        return (
            self._db_path is not None
            and Path(self._db_path).resolve() == db_path.resolve()
        )

    def _find_anchor(
        self, packet_id: str, conn: sqlite3.Connection | None = None
    ) -> ExperienceAnchor | None:
        if conn is not None:
            row = conn.execute(
                "SELECT packet_id, run_id, chain_id, parent_packet_id, created_at, "
                "depth, summary_hash, bridged_sessions FROM experience_continuity "
                "WHERE packet_id = ?",
                (packet_id,),
            ).fetchone()
            return ExperienceAnchor(*row) if row else None
        if self._db_path:
            with sqlite3.connect(self._db_path) as db:
                return self._find_anchor(packet_id, db)
        return self._anchors.get(packet_id)

    def _parent(
        self,
        packet_id: str,
        parent_packet_id: str,
        parent_run_id: str,
        conn: sqlite3.Connection | None = None,
    ) -> ExperienceAnchor | None:
        if not parent_packet_id:
            if parent_run_id:
                raise ValueError("parent run without packet")
            return None
        parent = self._find_anchor(parent_packet_id, conn)
        if parent is None or not parent_run_id or parent.run_id != parent_run_id:
            raise ValueError("missing or foreign parent")
        seen = {packet_id}
        current = parent
        while True:
            if current.packet_id in seen:
                raise ValueError("cyclic continuity")
            seen.add(current.packet_id)
            if not current.parent_packet_id:
                if current.depth != 1 or current.bridged_sessions != 0:
                    raise ValueError("invalid root")
                break
            predecessor = self._find_anchor(current.parent_packet_id, conn)
            if (
                predecessor is None
                or predecessor.chain_id != current.chain_id
                or predecessor.depth + 1 != current.depth
                or predecessor.bridged_sessions
                + int(predecessor.run_id != current.run_id)
                != current.bridged_sessions
            ):
                raise ValueError("invalid ancestry")
            current = predecessor
        return parent

    def anchor(
        self,
        *,
        packet_id: str,
        run_id: str,
        chain_id: str,
        parent_packet_id: str = "",
        parent_run_id: str = "",
        summary_hash: str = "",
        _conn: sqlite3.Connection | None = None,
    ) -> ExperienceAnchor:
        if not packet_id or not run_id or not chain_id:
            raise ValueError("anchor identity required")
        if _conn is not None and not self._db_path:
            raise ValueError("persistent continuity required")
        if self._db_path:
            with (
                nullcontext(_conn)
                if _conn is not None
                else sqlite3.connect(self._db_path) as conn
            ):
                if _conn is None:
                    conn.execute("BEGIN IMMEDIATE")
                elif not conn.in_transaction:
                    raise ValueError("owned transaction required")
                result = self._make_anchor(
                    packet_id,
                    run_id,
                    chain_id,
                    parent_packet_id,
                    parent_run_id,
                    summary_hash,
                    conn,
                )
                conn.execute(
                    """INSERT INTO experience_continuity
                    (packet_id, run_id, chain_id, parent_packet_id, created_at,
                    depth, summary_hash, bridged_sessions)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        result.packet_id,
                        result.run_id,
                        result.chain_id,
                        result.parent_packet_id,
                        result.created_at,
                        result.depth,
                        result.summary_hash,
                        result.bridged_sessions,
                    ),
                )
            return result
        result = self._make_anchor(
            packet_id, run_id, chain_id, parent_packet_id, parent_run_id, summary_hash
        )
        self._anchors[packet_id] = result
        return result

    def _make_anchor(
        self,
        packet_id: str,
        run_id: str,
        chain_id: str,
        parent_packet_id: str,
        parent_run_id: str,
        summary_hash: str,
        conn: sqlite3.Connection | None = None,
    ) -> ExperienceAnchor:
        if self._find_anchor(packet_id, conn):
            raise ValueError("duplicate anchor")
        parent = self._parent(packet_id, parent_packet_id, parent_run_id, conn)
        if parent and parent.chain_id != chain_id:
            raise ValueError("foreign chain")
        if not parent:
            existing = (
                conn.execute(
                    "SELECT 1 FROM experience_continuity WHERE chain_id = ? LIMIT 1",
                    (chain_id,),
                ).fetchone()
                if conn is not None
                else any(a.chain_id == chain_id for a in self._anchors.values())
            )
            if existing:
                raise ValueError("duplicate chain root")
        return ExperienceAnchor(
            packet_id=packet_id,
            run_id=run_id,
            chain_id=chain_id,
            parent_packet_id=parent_packet_id,
            created_at=utc_now(),
            depth=parent.depth + 1 if parent else 1,
            summary_hash=summary_hash,
            bridged_sessions=(
                parent.bridged_sessions + int(parent.run_id != run_id) if parent else 0
            ),
        )

    def build_chain(
        self,
        *,
        packet_id: str,
        parent_packet_id: str = "",
        parent_run_id: str = "",
        run_id: str = "",
        hops: list[str] | None = None,
        _conn: sqlite3.Connection | None = None,
    ) -> dict[str, Any]:
        if parent_packet_id and not run_id:
            raise ValueError("child run required")
        parent = self._parent(packet_id, parent_packet_id, parent_run_id, _conn)
        hop_list = list(hops or [])
        if parent:
            hop_list.append(parent.packet_id)
        return {
            "chain_id": parent.chain_id if parent else new_qualia_id("chain"),
            "parent_packet_id": parent_packet_id,
            "parent_run_id": parent_run_id,
            "depth": parent.depth + 1 if parent else 1,
            "hops": hop_list[-20:],
            "bridged_sessions": (
                parent.bridged_sessions + int(parent.run_id != run_id) if parent else 0
            ),
        }

    def get_history(
        self,
        *,
        chain_id: str | None = None,
        packet_id: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        limit = max(0, min(limit, 1000))
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                rows = conn.execute(
                    "SELECT packet_id, run_id, chain_id, parent_packet_id, created_at, "
                    "depth, summary_hash, bridged_sessions FROM experience_continuity "
                    "WHERE (? IS NULL OR chain_id = ?) AND (? IS NULL OR packet_id = ?) "
                    "ORDER BY depth DESC, packet_id LIMIT ?",
                    (chain_id, chain_id, packet_id, packet_id, limit),
                ).fetchall()
            return [ExperienceAnchor(*row).to_dict() for row in rows]
        anchors = [
            a
            for a in self._anchors.values()
            if (chain_id is None or a.chain_id == chain_id)
            and (packet_id is None or a.packet_id == packet_id)
        ]
        return [
            a.to_dict()
            for a in sorted(anchors, key=lambda a: (-a.depth, a.packet_id))[:limit]
        ]

    def chain_length(self, chain_id: str) -> int:
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                row = conn.execute(
                    "SELECT COUNT(*) FROM experience_continuity WHERE chain_id = ?",
                    (chain_id,),
                ).fetchone()
                return int(row[0])
        return sum(a.chain_id == chain_id for a in self._anchors.values())

    def detect_session_bridges(self, run_id: str) -> list[dict[str, Any]]:
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                rows = conn.execute(
                    """SELECT c.packet_id, c.run_id, p.packet_id, c.bridged_sessions
                    FROM experience_continuity c JOIN experience_continuity p
                    ON c.parent_packet_id = p.packet_id AND c.chain_id = p.chain_id
                    WHERE p.run_id = ? AND c.run_id != ?""",
                    (run_id, run_id),
                ).fetchall()
        else:
            rows = [
                (a.packet_id, a.run_id, parent.packet_id, a.bridged_sessions)
                for a in self._anchors.values()
                if a.run_id != run_id
                and (parent := self._anchors.get(a.parent_packet_id))
                and parent.run_id == run_id
                and parent.chain_id == a.chain_id
            ]
        return [
            {
                "child_packet": child,
                "child_run": child_run,
                "parent_packet": parent,
                "bridged_sessions": bridges,
            }
            for child, child_run, parent, bridges in rows
        ]
