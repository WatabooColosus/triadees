"""Experimental handoff from Hypothalamus experience to Central review."""

from __future__ import annotations

from math import isfinite
from typing import Any

from triade.core.architecture_contract import learning_route
from triade.qualia.contracts import NeuronExperience, QualiaState


def _unit(value: float) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
        and 0 <= value <= 1
    )


def propose_learning_mission(
    *,
    state: QualiaState,
    experience: NeuronExperience,
    reuse_capability: bool,
) -> dict[str, Any]:
    """Describe a candidate only. Central must independently authorize any work."""
    if not state.run_id or state.run_id != experience.run_id:
        raise ValueError("foreign or missing run")
    if not all(
        _unit(value)
        for value in (
            state.curiosity,
            state.risk,
            state.saturation,
            state.confidence,
            experience.confidence,
        )
    ):
        raise ValueError("invalid Qualia state")
    if experience.risk not in {"low", "medium", "high", "critical"}:
        raise ValueError("unknown experience risk")
    result: dict[str, Any] = {
        "run_id": state.run_id,
        "experience_id": experience.id,
        "source": "hypothalamus_qualia",
        "execution_authorized": False,
        "promotion_allowed": False,
        "competence_certified": False,
    }
    if (
        state.risk >= 0.75
        or experience.risk in {"high", "critical"}
        or state.recommended_action == "review_safety"
    ):
        return {**result, "status": "safety_review", "steps": []}
    if state.saturation >= 0.8:
        return {**result, "status": "defer_resource_review", "steps": []}
    need = experience.proposed_learning.strip()
    if not need:
        return {**result, "status": "observe", "steps": []}
    if len(need) > 1024 or len(experience.evidence_refs) > 16:
        return {**result, "status": "bounded_review_required", "steps": []}
    if any(
        not isinstance(ref, str) or not ref.strip() or len(ref) > 512
        for ref in experience.evidence_refs
    ):
        return {**result, "status": "needs_evidence", "steps": []}
    route = learning_route(
        run_id=state.run_id,
        need=need,
        evidence_refs=experience.evidence_refs,
        reuse_capability=reuse_capability,
    )
    return {
        **result,
        **route,
        "curiosity": state.curiosity,
        "evidence_verified": False,
        "requires_central_review": True,
    }
