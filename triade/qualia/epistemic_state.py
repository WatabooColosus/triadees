"""Epistemic projection over an ontology review; never grants truth authority."""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class EpistemicState(StrEnum):
    UNKNOWN = "unknown"
    OBSERVED = "observed"
    HYPOTHETICAL = "hypothetical"
    DEDUCED = "deduced"
    CONTESTED = "contested"
    VERIFIED = "verified"


def project_epistemic_state(review: dict[str, Any]) -> dict[str, Any]:
    """Distinguish graph observations from conditional proofs and factual truth.

    Verified is reserved for a future independent evidence verifier.
    No database evidence-level label is sufficient to reach that state.
    """
    result: dict[str, Any] = {
        "state": EpistemicState.UNKNOWN.value,
        "scope": "reviewed_ontology_snapshot",
        "nodes": [],
        "deductions": [],
        "conflict_refs": [],
        "truth_verified": False,
        "promotion_allowed": False,
        "verification_authority": "not_connected",
    }
    status = review.get("status")
    if status not in {"observed", "contested"}:
        return result
    conflicts = review.get("conflicts", [])
    contested = status == "contested" or bool(conflicts)
    for node in review.get("nodes", []):
        if contested or node["evidence_level"] == "contested":
            state = EpistemicState.CONTESTED
            contested = True
        elif node["node_type"] == "hypothesis":
            state = EpistemicState.HYPOTHETICAL
        else:
            state = EpistemicState.OBSERVED
        result["nodes"].append(
            {
                "node_id": node["node_id"],
                "state": state.value,
                "scope": "recorded_claim_not_fact_check",
                "recorded_evidence_level": node["evidence_level"],
            }
        )
    if contested:
        result["state"] = EpistemicState.CONTESTED.value
        result["conflict_refs"] = list(conflicts)
        # A contested review cannot authorize any of its constituent claims.
        for node in result["nodes"]:
            node["state"] = EpistemicState.CONTESTED.value
        return result
    logic = review.get("conditional_logic", {})
    if logic.get("status") == "observed":
        for check in logic.get("checks", []):
            if check.get("logic_status") == "se_deduce":
                result["deductions"].append(
                    {
                        "state": EpistemicState.DEDUCED.value,
                        "scope": "conditional_dependency_only",
                        "node_ids": list(check["node_ids"]),
                        "edge_ids": list(check["edge_ids"]),
                        "formula": check["formula"],
                    }
                )
    if result["deductions"]:
        result["state"] = EpistemicState.DEDUCED.value
    elif result["nodes"]:
        result["state"] = EpistemicState.OBSERVED.value
        if all(
            node["state"] == EpistemicState.HYPOTHETICAL.value
            for node in result["nodes"]
        ):
            result["state"] = EpistemicState.HYPOTHETICAL.value
    return result
