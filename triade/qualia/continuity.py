"""Continuidad temporal: encadena experiencias Qualia entre runs.

Permite al sistema preguntar "¿qué pasó justo antes?" y mantener coherencia
narrativa entre ejecuciones. No asume persistencia automática: cada run
declara explícitamente su padre si existe.
"""

from __future__ import annotations

import json
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from triade.core.contracts import utc_now
from triade.db import sqlite3

from .contracts import new_qualia_id
from .qualia_packet import QualiaPacket

MAX_ARCHIVE_BYTES = 256 * 1024


@dataclass(slots=True)
class ExperienceAnchor:
    """Ancla una experiencia al historial de ContinuityChain."""

    packet_id: str
    run_id: str
    chain_id: str
    parent_packet_id: str
    created_at: str
    depth: int = 0
    summary_hash: str = ""
    bridged_sessions: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "packet_id": self.packet_id,
            "run_id": self.run_id,
            "chain_id": self.chain_id,
            "parent_packet_id": self.parent_packet_id,
            "created_at": self.created_at,
            "depth": self.depth,
            "summary_hash": self.summary_hash,
            "bridged_sessions": self.bridged_sessions,
        }


class ContinuityEngine:
    """Gestiona la cadena de continuidad entre experiencias Qualia.

    Cada run puede referenciar un packet padre de un run anterior.
    La engine calcula la profundidad de la cadena y detecta puentes
    entre sesiones (runs separados).
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = str(db_path) if db_path else None
        self._anchors: list[ExperienceAnchor] = []
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute("""CREATE TABLE IF NOT EXISTS experience_continuity (
                    packet_id TEXT PRIMARY KEY, run_id TEXT NOT NULL,
                    chain_id TEXT NOT NULL, parent_packet_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, depth INTEGER NOT NULL,
                    summary_hash TEXT NOT NULL, bridged_sessions INTEGER NOT NULL
                )""")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_experience_continuity_chain "
                    "ON experience_continuity(chain_id,depth)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_experience_continuity_parent "
                    "ON experience_continuity(parent_packet_id)"
                )
                conn.execute("""CREATE TABLE IF NOT EXISTS experience_packet_archive (
                    packet_id TEXT PRIMARY KEY REFERENCES experience_continuity(packet_id),
                    schema_version INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL
                )""")

    def anchor(
        self,
        *,
        packet_id: str,
        run_id: str,
        chain_id: str,
        parent_packet_id: str = "",
        summary_hash: str = "",
        packet: QualiaPacket | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> ExperienceAnchor:
        """Registra un ancla de continuidad para un paquete."""
        if not packet_id or not run_id or not chain_id:
            raise ValueError("continuity identity required")
        if self._find_anchor(packet_id) is not None or packet_id == parent_packet_id:
            raise ValueError("duplicate or self-referential continuity anchor")
        parent = self._find_anchor(parent_packet_id) if parent_packet_id else None
        if parent_packet_id and parent is None:
            raise ValueError("continuity parent missing")
        if parent and parent.chain_id != chain_id:
            raise ValueError("continuity chain mismatch")
        anchor = ExperienceAnchor(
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
        if packet is not None and not self._db_path:
            raise ValueError("packet archive requires persistent continuity")
        if self._db_path:
            self._persist_anchor(anchor, packet, connection=connection)
        else:
            self._anchors.append(anchor)

        return anchor

    def build_chain(
        self,
        *,
        packet_id: str,
        parent_packet_id: str = "",
        parent_run_id: str = "",
        run_id: str = "",
        hops: list[str] | None = None,
    ) -> dict[str, Any]:
        """Construye un ContinuityChain dict para insertar en QualiaPacket."""
        parent = self._find_anchor(parent_packet_id) if parent_packet_id else None
        if parent_packet_id and parent is None:
            raise ValueError("continuity parent missing")
        if parent and parent_run_id and parent.run_id != parent_run_id:
            raise ValueError("continuity parent run mismatch")
        depth = parent.depth + 1 if parent else 1
        chain_id = parent.chain_id if parent else new_qualia_id("chain")
        hop_list = list(hops or [])
        if parent_packet_id:
            hop_list.append(parent_packet_id)

        bridged = 0
        if parent:
            bridged = parent.bridged_sessions + int(
                bool(run_id) and parent.run_id != run_id
            )

        return {
            "chain_id": chain_id,
            "parent_packet_id": parent_packet_id,
            "parent_run_id": parent.run_id if parent else "",
            "depth": depth,
            "hops": hop_list[-20:],
            "bridged_sessions": bridged,
        }

    def get_history(
        self,
        *,
        chain_id: str | None = None,
        packet_id: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Recupera historial de anclas, filtrado por chain o packet."""
        limit = max(0, min(200, limit))
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                rows = conn.execute(
                    "SELECT packet_id,run_id,chain_id,parent_packet_id,created_at,"
                    "depth,summary_hash,bridged_sessions FROM experience_continuity "
                    "WHERE (? IS NULL OR chain_id=?) AND (? IS NULL OR packet_id=?) "
                    "ORDER BY depth DESC, packet_id LIMIT ?",
                    (chain_id, chain_id, packet_id, packet_id, limit),
                ).fetchall()
            return [ExperienceAnchor(*row).to_dict() for row in rows]
        anchors = self._anchors
        if chain_id:
            anchors = [a for a in anchors if a.chain_id == chain_id]
        if packet_id:
            anchors = [a for a in anchors if a.packet_id == packet_id]
        anchors = sorted(anchors, key=lambda a: a.depth, reverse=True)
        return [a.to_dict() for a in anchors[:limit]]

    def chain_length(self, chain_id: str) -> int:
        """Devuelve la longitud de una cadena específica."""
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                return int(
                    conn.execute(
                        "SELECT COUNT(*) FROM experience_continuity WHERE chain_id=?",
                        (chain_id,),
                    ).fetchone()[0]
                )
        return sum(1 for a in self._anchors if a.chain_id == chain_id)

    def detect_session_bridges(self, run_id: str) -> list[dict[str, Any]]:
        """Detecta puentes de sesión para un run dado (padres de otros runs)."""
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                rows = conn.execute(
                    "SELECT c.packet_id,c.run_id,p.packet_id,c.bridged_sessions "
                    "FROM experience_continuity c JOIN experience_continuity p "
                    "ON c.parent_packet_id=p.packet_id WHERE p.run_id=? "
                    "AND c.run_id<>p.run_id ORDER BY c.depth,c.packet_id LIMIT 200",
                    (run_id,),
                ).fetchall()
            return [
                dict(
                    zip(
                        (
                            "child_packet",
                            "child_run",
                            "parent_packet",
                            "bridged_sessions",
                        ),
                        row,
                        strict=True,
                    )
                )
                for row in rows
            ]
        bridges = []
        for a in self._anchors:
            if a.run_id != run_id and a.parent_packet_id:
                parent = self._find_anchor(a.parent_packet_id)
                if parent and parent.run_id == run_id:
                    bridges.append(
                        {
                            "child_packet": a.packet_id,
                            "child_run": a.run_id,
                            "parent_packet": parent.packet_id,
                            "bridged_sessions": a.bridged_sessions,
                        }
                    )
        return bridges

    def _find_anchor(self, packet_id: str) -> ExperienceAnchor | None:
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                row = conn.execute(
                    "SELECT packet_id,run_id,chain_id,parent_packet_id,created_at,"
                    "depth,summary_hash,bridged_sessions FROM experience_continuity "
                    "WHERE packet_id=?",
                    (packet_id,),
                ).fetchone()
            return ExperienceAnchor(*row) if row else None
        for a in reversed(self._anchors):
            if a.packet_id == packet_id:
                return a
        return None

    def _persist_anchor(
        self,
        anchor: ExperienceAnchor,
        packet: QualiaPacket | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        if not self._db_path:
            return
        payload = None
        if packet is not None:
            self._validate_archive_anchor(packet, anchor)
            payload = json.dumps(
                asdict(packet), ensure_ascii=False, sort_keys=True, allow_nan=False
            )
            if len(payload.encode("utf-8")) > MAX_ARCHIVE_BYTES:
                raise ValueError("Qualia archive exceeds byte budget")
        with (
            sqlite3.connect(self._db_path)
            if connection is None
            else nullcontext(connection)
        ) as conn:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute(
                """
                INSERT INTO experience_continuity
                    (packet_id, run_id, chain_id, parent_packet_id,
                     created_at, depth, summary_hash, bridged_sessions)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    anchor.packet_id,
                    anchor.run_id,
                    anchor.chain_id,
                    anchor.parent_packet_id,
                    anchor.created_at,
                    anchor.depth,
                    anchor.summary_hash,
                    anchor.bridged_sessions,
                ),
            )
            if payload is not None:
                conn.execute(
                    "INSERT INTO experience_packet_archive VALUES (?,1,?,?)",
                    (
                        anchor.packet_id,
                        payload,
                        sha256(payload.encode("utf-8")).hexdigest(),
                    ),
                )

    @staticmethod
    def _validate_archive_anchor(
        packet: QualiaPacket, anchor: ExperienceAnchor
    ) -> None:
        chain = packet.continuity
        observation = packet.experience.get("observation")
        if (
            packet.id != anchor.packet_id
            or packet.run_id != anchor.run_id
            or packet.experience.get("run_id") != anchor.run_id
            or chain.chain_id != anchor.chain_id
            or chain.parent_packet_id != anchor.parent_packet_id
            or chain.depth != anchor.depth
            or chain.bridged_sessions != anchor.bridged_sessions
            or not isinstance(observation, str)
            or sha256(observation.encode("utf-8")).hexdigest() != anchor.summary_hash
            or packet.signal is None
            or packet.state is None
        ):
            raise ValueError("Qualia archive anchor mismatch")

    def restore_packet(self, packet_id: str) -> QualiaPacket:
        """Verify persisted bytes and ancestry metadata; not an authenticity proof."""
        if not self._db_path:
            raise ValueError("packet archive requires persistent continuity")
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute(
                "SELECT a.packet_id,a.run_id,a.chain_id,a.parent_packet_id,"
                "a.created_at,a.depth,a.summary_hash,a.bridged_sessions,"
                "p.schema_version,p.payload_json,p.payload_sha256 "
                "FROM experience_continuity a JOIN experience_packet_archive p "
                "ON a.packet_id=p.packet_id WHERE a.packet_id=? "
                "AND length(CAST(p.payload_json AS BLOB))<=?",
                (packet_id, MAX_ARCHIVE_BYTES),
            ).fetchone()
        if row is None:
            raise ValueError("complete Qualia archive unavailable")
        anchor = ExperienceAnchor(*row[:8])
        version, payload, digest = row[8:]
        if version != 1 or sha256(payload.encode("utf-8")).hexdigest() != digest:
            raise ValueError("Qualia archive integrity mismatch")
        packet = QualiaPacket.from_archive(json.loads(payload))
        self._validate_archive_anchor(packet, anchor)
        parent = (
            self._find_anchor(anchor.parent_packet_id)
            if anchor.parent_packet_id
            else None
        )
        if anchor.parent_packet_id:
            if (
                parent is None
                or parent.packet_id == anchor.packet_id
                or parent.chain_id != anchor.chain_id
                or parent.run_id != packet.continuity.parent_run_id
                or anchor.depth != parent.depth + 1
                or anchor.bridged_sessions
                != parent.bridged_sessions + int(parent.run_id != anchor.run_id)
            ):
                raise ValueError("Qualia archive ancestry integrity mismatch")
        elif (
            packet.continuity.parent_run_id
            or anchor.depth != 1
            or anchor.bridged_sessions != 0
        ):
            raise ValueError("Qualia archive root integrity mismatch")
        return packet

    def restore_window(
        self, packet_id: str, predecessors: int = 16
    ) -> list[QualiaPacket]:
        """Follow explicit parents; never substitute an unrelated experience."""
        if type(predecessors) is not int or not 0 <= predecessors <= 16:
            raise ValueError("archive window must be in 0..16 predecessors")
        result = []
        seen = set()
        current = packet_id
        for _ in range(predecessors + 1):
            if not current:
                break
            if current in seen:
                raise ValueError("archive ancestry cycle")
            seen.add(current)
            packet = self.restore_packet(current)
            result.append(packet)
            current = packet.continuity.parent_packet_id
        if not result:
            raise ValueError("archive packet identity required")
        return result
