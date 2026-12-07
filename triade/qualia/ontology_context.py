"""Read-only ontology projection for isolated Qualia experiments."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from triade.db import sqlite3

from .qualia_packet import QualiaPacket

MAX_NODES = 16
MAX_EDGES = 64
MAX_TEXT = 1024


def project_ontology(
    db_path: str | Path,
    *,
    packet: QualiaPacket,
    domain: str,
    node_ids: list[int],
) -> dict[str, Any]:
    """Return candidate context, never verified evidence or an identity update.

    The caller must authorize the database, domain and IDs before invocation.
    This experimental adapter is not an authentication boundary.
    """
    if not isinstance(packet, QualiaPacket):
        raise TypeError("QualiaPacket required")
    if not packet.run_id or not domain.strip() or len(domain) > 128:
        raise ValueError("run and bounded domain required")
    if not 1 <= len(node_ids) <= MAX_NODES:
        raise ValueError("invalid node budget")
    if any(type(n) is not int or not 0 < n < 2**63 for n in node_ids):
        raise ValueError("invalid node identity")
    ids = sorted(set(node_ids))
    marks = ",".join("?" for _ in ids)
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
        nodes = conn.execute(
            f"""SELECT id, node_type, substr(content, 1, ?) AS content,
            domain, evidence_level, confidence,
            substr(source_ref, 1, ?) AS source_ref
            FROM kg_nodes WHERE domain = ? AND id IN ({marks}) ORDER BY id""",
            (MAX_TEXT, MAX_TEXT, domain, *ids),
        ).fetchall()
        if len(nodes) != len(ids):
            raise ValueError("missing or foreign node")
        edges = conn.execute(
            f"""SELECT id, source_id, target_id, relation_type, weight,
            CASE WHEN length(evidence_refs) <= ? THEN evidence_refs ELSE NULL END
            AS evidence_refs
            FROM kg_edges WHERE source_id IN ({marks})
            AND target_id IN ({marks}) ORDER BY id LIMIT ?""",
            (MAX_TEXT, *ids, *ids, MAX_EDGES + 1),
        ).fetchall()
        # Only return contradiction IDs, never content or foreign node IDs.
        conflict = conn.execute(
            f"""SELECT 1 FROM kg_contradictions
            WHERE resolution_status != 'resolved'
            AND (node_a_id IN ({marks}) OR node_b_id IN ({marks})) LIMIT 1""",
            (*ids, *ids),
        ).fetchone()
        # Also detect raw contradictory edges, even before they are registered.
        raw_conflict = conn.execute(
            f"""SELECT 1 FROM kg_edges WHERE relation_type = 'contradicts'
            AND (source_id IN ({marks}) OR target_id IN ({marks})) LIMIT 1""",
            (*ids, *ids),
        ).fetchone()
    if len(edges) > MAX_EDGES:
        raise ValueError("edge budget exceeded")
    relations = []
    for row in edges:
        edge = dict(row)
        try:
            refs = json.loads(edge["evidence_refs"] or "null")
        except (TypeError, ValueError):
            refs = None
        if (
            not isinstance(refs, list)
            or not refs
            or any(not isinstance(ref, str) or not ref.strip() for ref in refs)
        ):
            edge["evidence_refs"] = []
            edge["provenance"] = "missing_or_invalid"
        else:
            edge["evidence_refs"] = refs
            edge["provenance"] = "declared_not_verified"
        relations.append(edge)
    blocked = conflict is not None or raw_conflict is not None
    return {
        "run_id": packet.run_id,
        "packet_id": packet.id,
        "domain": domain,
        "status": "contradiction_review" if blocked else "candidate_context",
        "nodes": [dict(row) for row in nodes],
        "relations": relations,
        "has_conflict": blocked,
        "verified": False,
        "promotion_allowed": False,
    }
