"""Conditional logic over reviewed dependency paths, never factual promotion."""

from __future__ import annotations

from typing import Any

from triade.core.symbolic_logic import evaluate_logic
from triade.qualia.ontology_reasoning import MAX_PATHS, MAX_STEPS


def check_dependency_conditions(
    reasoning: dict[str, Any], relations: list[dict[str, Any]]
) -> dict[str, Any]:
    """Check hypothetical necessity: satisfying a node requires its dependency.

    A depends_on relation is not itself a truth implication. The formula
    models a stated interpretation of satisfaction, not actual node truth.
    """
    result: dict[str, Any] = {
        "status": "not_reviewed",
        "interpretation": "hypothetical_dependency_satisfaction",
        "checks": [],
        "truth_verified": False,
        "promotion_allowed": False,
    }
    if reasoning.get("status") != "observed":
        return {**result, "status": reasoning.get("status", "not_reviewed")}
    paths = reasoning.get("paths", [])
    if len(paths) > MAX_PATHS or len(relations) > 64:
        return {**result, "status": "budget_exceeded"}
    if any(edge["relation_type"] == "contradicts" for edge in relations):
        return {**result, "status": "blocked_conflict"}
    edges = {edge["edge_id"]: edge for edge in relations}
    checks = []
    for path in paths:
        ids = path["node_ids"]
        proof = path["edge_ids"]
        if (
            not 2 <= len(proof) <= MAX_STEPS
            or len(ids) != len(proof) + 1
            or len(set(ids)) != len(ids)
        ):
            return {**result, "status": "invalid_path"}
        for index, edge_id in enumerate(proof):
            edge = edges.get(edge_id)
            if (
                edge is None
                or edge["relation_type"] != "depends_on"
                or edge["source_id"] != ids[index]
                or edge["target_id"] != ids[index + 1]
            ):
                return {**result, "status": "invalid_path"}
        variables = "ABCD"[: len(ids)]
        premises = [
            f"(no {left} o {right})"
            for left, right in zip(variables[:-1], variables[1:], strict=True)
        ]
        formula = " y ".join([*premises, variables[0]]) + f" => {variables[-1]}"
        evaluation = evaluate_logic(formula)
        checks.append(
            {
                "node_ids": list(ids),
                "edge_ids": list(proof),
                "variable_nodes": dict(zip(variables, ids, strict=True)),
                "formula": formula,
                "logic_status": evaluation["status"],
                "assignments_checked": evaluation["assignments_checked"],
                "truth_verified": False,
            }
        )
    return {**result, "status": "observed", "checks": checks}
