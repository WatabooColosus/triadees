"""Read-only ontology evidence for prepared lessons, owned by Qualia."""

from __future__ import annotations

from typing import Any

from triade.db import sqlite3
from triade.qualia.ontology_logic import check_dependency_conditions
from triade.qualia.ontology_reasoning import dependency_paths

MAX_MATCHES = 32
MAX_RELATIONS = 64


def review_lesson_graph(
    conn: sqlite3.Connection,
    *,
    domain: str,
    materials: list[tuple[str, str]],
) -> dict[str, Any]:
    """Match exact claim/source pairs; never promote or infer new facts.

    Run on the same read transaction as the lesson. A graph relation is
    evidence of a recorded association, not proof of its semantic truth.
    """
    result: dict[str, Any] = {
        "status": "unavailable",
        "nodes": [],
        "relations": [],
        "conflicts": [],
        "dependency_paths": [],
        "reasoning_status": "not_reviewed",
        "conditional_logic": {"status": "not_reviewed", "checks": []},
        "promotion_allowed": False,
        "truth_verified": False,
    }
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not {"kg_nodes", "kg_edges", "kg_contradictions"}.issubset(tables):
        return result
    nodes: dict[int, dict[str, Any]] = {}
    for claim, source in materials:
        rows = conn.execute(
            """SELECT id,node_type,evidence_level FROM kg_nodes
            WHERE domain=? AND content=? AND source_ref=?
            AND node_type IN ('fact','claim','hypothesis')
            ORDER BY id LIMIT ?""",
            (domain, claim, source, MAX_MATCHES + 1),
        ).fetchall()
        for node_id, node_type, level in rows:
            nodes[node_id] = {
                "node_id": node_id,
                "node_type": node_type,
                "evidence_level": level,
            }
        if len(nodes) > MAX_MATCHES:
            return {**result, "status": "review_budget_exceeded"}
    if not nodes:
        return {**result, "status": "no_exact_match"}
    ids = sorted(nodes)
    placeholders = ",".join("?" for _ in ids)
    # Check all incident contradiction edges, including other domains.
    edges = conn.execute(
        f"""SELECT id,source_id,target_id,relation_type FROM kg_edges
        WHERE source_id IN ({placeholders}) OR target_id IN ({placeholders})
        ORDER BY id LIMIT ?""",
        (*ids, *ids, MAX_RELATIONS + 1),
    ).fetchall()
    if len(edges) > MAX_RELATIONS:
        return {**result, "status": "review_budget_exceeded"}
    contradictions = conn.execute(
        f"""SELECT id FROM kg_contradictions
        WHERE resolution_status != 'resolved'
        AND (node_a_id IN ({placeholders}) OR node_b_id IN ({placeholders}))
        ORDER BY id LIMIT ?""",
        (*ids, *ids, MAX_RELATIONS + 1),
    ).fetchall()
    if len(contradictions) > MAX_RELATIONS:
        return {**result, "status": "review_budget_exceeded"}
    conflicts = [
        f"kg_node:{node_id}"
        for node_id in ids
        if nodes[node_id]["evidence_level"] == "contested"
    ]
    conflicts.extend(f"kg_contradiction:{row[0]}" for row in contradictions)
    conflicts.extend(f"kg_edge:{edge[0]}" for edge in edges if edge[3] == "contradicts")
    relations = [
        {
            "edge_id": edge_id,
            "source_id": source,
            "target_id": target,
            "relation_type": relation,
        }
        for edge_id, source, target, relation in edges
        if source in nodes and target in nodes
    ]
    reasoning = (
        {"status": "blocked_conflict", "paths": []}
        if conflicts
        else dependency_paths(ids, relations)
    )
    return {
        **result,
        "dependency_paths": reasoning["paths"],
        "reasoning_status": reasoning["status"],
        "conditional_logic": check_dependency_conditions(reasoning, relations),
        "status": "contested" if conflicts else "observed",
        "nodes": [nodes[node_id] for node_id in ids],
        "relations": relations,
        "conflicts": conflicts,
    }
