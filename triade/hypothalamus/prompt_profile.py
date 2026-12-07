"""Candidate prompt style profile: no runtime execution or identity updates."""

from __future__ import annotations

from math import isfinite


def propose_prompt_profile(
    *,
    humility: float,
    patience: float,
    diligence: float,
    curiosity: float,
    uncertainty: float,
    load: float,
    risk: str,
) -> dict[str, object]:
    """Use bounded functional signals; never rewrite the user request."""
    values = (humility, patience, diligence, curiosity, uncertainty, load)
    if any(
        isinstance(v, bool) or not isfinite(v) or not 0 <= v <= 1 for v in values
    ):
        raise ValueError("invalid functional signal")
    if risk not in {"low", "medium", "high", "critical"}:
        raise ValueError("invalid risk")
    input_hints: list[str] = []
    output_hints: list[str] = []
    if risk in {"high", "critical"}:
        status = "safety_review"
    elif load >= 0.8:
        status = "resource_review"
    else:
        status = "candidate_profile"
        if uncertainty >= 0.6 or humility >= 0.7:
            input_hints.append("separate_assumptions_from_evidence")
            output_hints.append("state_material_uncertainty")
        if curiosity >= 0.7:
            input_hints.append("identify_relevant_knowledge_gaps")
        if patience >= 0.7:
            output_hints.append("explain_steps_when_helpful")
        if diligence >= 0.7:
            output_hints.append("check_requested_deliverables")
    return {
        "status": status,
        "input_hints": input_hints,
        "output_hints": output_hints,
        "preserve_user_request": True,
        "preserve_system_policy": True,
        "execution_authorized": False,
        "promotion_allowed": False,
    }
