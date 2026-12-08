"""Bounded structural deductions, not verification of semantic truth."""

from __future__ import annotations

from typing import Any

MAX_NODES = 32
MAX_EDGES = 64
MAX_PATHS = 32
MAX_STEPS = 3


def dependency_paths(
    node_ids: list[int], relations: list[dict[str, Any]]
) -> dict[str, Any]:
    """Return directed dependency chains over an already reviewed subgraph.

    A path is a structural hypothesis, not a new asserted depends_on edge.
    No reversal, no support transitivity, no truth or confidence propagation.
    """
    if len(node_ids) > MAX_NODES or len(relations) > MAX_EDGES:
        return {"status": "budget_exceeded", "paths": []}
    if any(edge["relation_type"] == "contradicts" for edge in relations):
        return {"status": "blocked_conflict", "paths": []}
    allowed = set(node_ids)
    adjacency: dict[int, list[tuple[int, int]]] = {}
    for edge in sorted(relations, key=lambda row: row["edge_id"]):
        source, target = edge["source_id"], edge["target_id"]
        if (
            edge["relation_type"] == "depends_on"
            and source in allowed
            and target in allowed
            and source != target
        ):
            adjacency.setdefault(source, []).append((target, edge["edge_id"]))
    paths: list[dict[str, Any]] = []
    seen: set[tuple[int, ...]] = set()
    # Bound expansion even in a dense cyclic graph. Duplicate paths are not
    # additional evidence. Never return a partial result as complete.
    remaining = 512
    for source in sorted(allowed):
        pending: list[tuple[list[int], list[int]]] = [([source], [])]
        while pending:
            chain, proof = pending.pop()
            if len(proof) >= MAX_STEPS:
                continue
            for target, edge_id in adjacency.get(chain[-1], []):
                remaining -= 1
                if remaining < 0:
                    return {"status": "budget_exceeded", "paths": []}
                if target in chain:
                    continue
                next_chain = [*chain, target]
                next_proof = [*proof, edge_id]
                key = tuple(next_chain)
                if key in seen:
                    continue
                seen.add(key)
                if len(next_proof) >= 2:
                    paths.append(
                        {
                            "node_ids": next_chain,
                            "edge_ids": next_proof,
                            "kind": "dependency_chain",
                            "truth_verified": False,
                        }
                    )
                    if len(paths) > MAX_PATHS:
                        return {"status": "budget_exceeded", "paths": []}
                pending.append((next_chain, next_proof))
    return {"status": "observed", "paths": paths}
