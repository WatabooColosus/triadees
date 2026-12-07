"""Candidate curiosity signals from bounded Qualia review reports."""

from __future__ import annotations

from typing import Any


def review_needs(
    *,
    run_id: str,
    packet_id: str,
    experience_id: str,
    ontology: dict[str, Any],
    history: dict[str, Any],
) -> dict[str, Any]:
    """Describe questions for Central, not facts, permissions or PV-7 updates."""
    if not all(
        isinstance(ref, str) and 0 < len(ref.strip()) <= 256
        for ref in (run_id, packet_id, experience_id)
    ):
        raise ValueError("bounded identities required")
    for report, key, expected in (
        (ontology, "packet_id", packet_id),
        (history, "experience_id", experience_id),
    ):
        if report.get("run_id") != run_id or report.get(key) != expected:
            raise ValueError("foreign review report")
        if (
            report.get("verified") is not False
            or report.get("promotion_allowed") is not False
        ):
            raise ValueError("candidate reports required")
    nodes = ontology.get("nodes")
    edges = ontology.get("relations")
    comparisons = history.get("comparisons")
    if not (
        isinstance(nodes, list)
        and 1 <= len(nodes) <= 16
        and isinstance(edges, list)
        and len(edges) <= 64
        and isinstance(comparisons, list)
        and 1 <= len(comparisons) <= 16
    ):
        raise ValueError("invalid report budget")
    conflict = ontology.get("has_conflict")
    if type(conflict) is not bool:
        raise ValueError("explicit conflict signal required")
    needs = []
    if conflict:
        needs.append("review_declared_ontological_conflict")
    if any(not node.get("source_ref") for node in nodes) or any(
        edge.get("provenance") != "declared_not_verified" for edge in edges
    ):
        needs.append("investigate_missing_provenance")
    if any(
        row.get("comparison") == "changed_recorded_content" for row in comparisons
    ):
        needs.append("investigate_historical_change")
    if any(
        row.get("comparison") == "same_recorded_content"
        and row.get("new_declared_refs") == 0
        for row in comparisons
    ):
        needs.append("seek_independent_corroboration")
    return {
        "run_id": run_id,
        "packet_id": packet_id,
        "experience_id": experience_id,
        "status": "central_review" if needs else "observe",
        "needs": needs,
        "verified": False,
        "execution_authorized": False,
        "promotion_allowed": False,
    }
