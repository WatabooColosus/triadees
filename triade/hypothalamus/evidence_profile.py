"""Evidence-aware candidate communication, without runtime prompt mutation."""

from __future__ import annotations

from math import isfinite
from typing import Any

from triade.qualia.curiosity_review import review_needs
from triade.qualia.qualia_packet import QualiaPacket

from .prompt_profile import propose_prompt_profile


def _unit(value: Any) -> float:
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("invalid functional signal")
    return float(value)


def propose_evidence_profile(
    *,
    packet: QualiaPacket,
    ontology: dict[str, Any],
    history: dict[str, Any],
    humility: float,
    patience: float,
    diligence: float,
    load: float,
    risk: str,
) -> dict[str, Any]:
    """Adapt candidate guidance from declared evidence, never certify its truth."""
    if not isinstance(packet, QualiaPacket):
        raise TypeError("QualiaPacket required")
    experience_id = packet.experience.get("id")
    if packet.experience.get("run_id") != packet.run_id:
        raise ValueError("foreign experience")
    state = packet.metadata.get("state")
    if not isinstance(state, dict) or state.get("run_id") != packet.run_id:
        raise ValueError("missing or foreign Qualia state")
    if risk not in {"low", "medium", "high", "critical"}:
        raise ValueError("invalid risk")
    confidence = _unit(state.get("confidence"))
    curiosity = _unit(state.get("curiosity"))
    state_risk = _unit(state.get("risk"))
    saturation = _unit(state.get("saturation"))
    refs = packet.evidence.sources
    if (
        not isinstance(refs, list)
        or len(refs) > 64
        or any(
            not isinstance(ref, str) or not 0 < len(ref.strip()) <= 1024
            for ref in refs
        )
    ):
        raise ValueError("invalid declared evidence")
    if type(packet.fragmentation.drift_detected) is not bool:
        raise ValueError("invalid fragmentation signal")
    review = review_needs(
        run_id=packet.run_id,
        packet_id=packet.id,
        experience_id=experience_id,
        ontology=ontology,
        history=history,
    )
    needs = review["needs"]
    conflict = (
        ontology["has_conflict"]
        or bool(packet.evidence.contradictions_found)
        or bool(packet.fragmentation.contradictions)
    )
    missing = not refs or "investigate_missing_provenance" in needs
    drift = packet.fragmentation.drift_detected
    uncertainty = max(0.6, 1.0 - confidence)
    if conflict or missing or drift:
        uncertainty = 1.0
    effective_risk = "high" if state_risk >= 0.75 and risk != "critical" else risk
    profile = propose_prompt_profile(
        humility=_unit(humility),
        patience=_unit(patience),
        diligence=_unit(diligence),
        curiosity=curiosity,
        uncertainty=uncertainty,
        load=max(_unit(load), saturation),
        risk=effective_risk,
    )
    # Only allow fixed hints; never insert untrusted ontology text into prompts.
    raw_input = profile["input_hints"]
    raw_output = profile["output_hints"]
    if not isinstance(raw_input, list) or not isinstance(raw_output, list):
        raise ValueError("invalid prompt profile")
    input_hints = list(raw_input)
    output_hints = list(raw_output)
    if profile["status"] == "candidate_profile":
        if conflict:
            input_hints.append("contrast_declared_conflicts")
            output_hints.append("do_not_resolve_conflict_without_evidence")
        if missing:
            input_hints.append("seek_relevant_provenance")
            output_hints.append("distinguish_missing_evidence_from_falsehood")
        if drift:
            input_hints.append("review_experiential_continuity")
        if "investigate_historical_change" in needs:
            input_hints.append("contrast_historical_change")
        if "seek_independent_corroboration" in needs:
            input_hints.append("seek_independent_corroboration")
    return {
        **profile,
        "run_id": packet.run_id,
        "packet_id": packet.id,
        "experience_id": experience_id,
        "input_hints": input_hints,
        "output_hints": output_hints,
        "uncertainty_floor": uncertainty,
        "conflict_reported": conflict,
        "missing_provenance": missing,
        "drift_reported": drift,
        "evidence_status": "declared_not_verified",
        "requires_central_review": True,
        "verified": False,
    }
