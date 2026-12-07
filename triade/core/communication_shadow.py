"""Shadow-only Central communication contract; never dispatches a model."""

from __future__ import annotations

import hashlib
from typing import Any

from triade.core.central import Central
from triade.core.contracts import (
    CrystalPacket,
    InputPacket,
    MemoryPacket,
    SafetyPacket,
    SignalPacket,
)

# Only these fixed instructions may enter the candidate system message.
INPUT_HINTS = {
    "separate_assumptions_from_evidence": "Distingue supuestos y evidencia.",
    "identify_relevant_knowledge_gaps": "Identifica vacíos pertinentes.",
    "contrast_declared_conflicts": "Contrasta los conflictos declarados.",
    "seek_relevant_provenance": "Busca procedencia pertinente si está disponible.",
    "review_experiential_continuity": "Revisa la continuidad de la experiencia.",
    "contrast_historical_change": "Contrasta cambios históricos.",
    "seek_independent_corroboration": "Busca corroboración independiente si existe.",
}
OUTPUT_HINTS = {
    "state_material_uncertainty": "Expresa incertidumbre material.",
    "explain_steps_when_helpful": "Explica los pasos cuando sea útil.",
    "check_requested_deliverables": "Comprueba los entregables solicitados.",
    "do_not_resolve_conflict_without_evidence": "No resuelvas conflictos sin evidencia.",
    "distinguish_missing_evidence_from_falsehood": "No confundas falta de evidencia con falsedad.",
}
PREFIX = "\nOrientaciones experimentales subordinadas a las reglas anteriores y al formato solicitado: "


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _render(profile: dict[str, Any]) -> str:
    parts = []
    for key, allowed in (
        ("input_hints", INPUT_HINTS),
        ("output_hints", OUTPUT_HINTS),
    ):
        hints = profile.get(key)
        if (
            not isinstance(hints, list)
            or len(hints) > len(allowed)
            or any(not isinstance(hint, str) or hint not in allowed for hint in hints)
            or len(set(hints)) != len(hints)
        ):
            raise ValueError("invalid candidate hint")
        parts.extend(allowed[hint] for hint in hints)
    return PREFIX + " ".join(parts) if parts else ""


def build_shadow(
    *,
    identity: str,
    request: InputPacket,
    signals: SignalPacket,
    memory: MemoryPacket,
    crystal: CrystalPacket,
    safety: SafetyPacket,
    plan: Any,
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Build baseline and candidate without changing input or calling a model."""
    if (
        not request.run_id
        or any(
            item.run_id != request.run_id
            for item in (signals, memory, crystal, safety)
        )
        or profile.get("run_id") != request.run_id
    ):
        raise ValueError("foreign communication scope")
    if (
        profile.get("verified") is not False
        or profile.get("execution_authorized") is not False
        or profile.get("promotion_allowed") is not False
        or profile.get("preserve_user_request") is not True
        or profile.get("preserve_system_policy") is not True
        or profile.get("requires_central_review") is not True
    ):
        raise ValueError("candidate profile required")
    status = profile.get("status")
    if status not in {"candidate_profile", "safety_review", "resource_review"}:
        raise ValueError("invalid profile status")
    suffix = _render(profile)
    if status != "candidate_profile" and suffix:
        raise ValueError("deferred profile must have no hints")
    if (
        safety.status != "approved"
        or safety.human_approval_required
        or safety.risk_level not in {"low", "medium"}
        or signals.risk not in {"low", "medium"}
    ):
        status = "safety_review"
        suffix = ""
    elif Central._declared_output_schema(request) is not None:
        status = "structured_contract_preserved"
        suffix = ""
    elif status != "candidate_profile":
        suffix = ""
    baseline = Central._build_prompt(
        identity,
        request,
        signals,
        memory,
        crystal,
        plan,
        Central._wants_internal_audit(request.user_input),
    )
    system = Central.system_prompt()
    return {
        "run_id": request.run_id,
        "status": status,
        "baseline_prompt": baseline,
        "candidate_prompt": baseline,
        "baseline_system": system,
        "candidate_system": system + suffix,
        "request_sha256": _sha(request.user_input),
        "execution_authorized": False,
        "promotion_allowed": False,
        "model_called": False,
    }


def verify_shadow(
    shadow: dict[str, Any], *, expected: dict[str, Any]
) -> dict[str, Any]:
    """Compare a captured draft to an independently rebuilt expected draft.

    Checks structural integrity only, not answer quality or trusted origin.
    """
    if shadow != expected or shadow.get("candidate_prompt") != shadow.get(
        "baseline_prompt"
    ):
        raise ValueError("shadow integrity mismatch")
    if shadow.get("baseline_system") != Central.system_prompt():
        raise ValueError("system contract mismatch")
    for flag in ("execution_authorized", "promotion_allowed", "model_called"):
        if shadow.get(flag) is not False:
            raise ValueError("shadow cannot authorize execution")
    return {
        "status": "structural_candidate_only",
        "run_id": shadow["run_id"],
        "candidate_sha256": _sha(shadow["candidate_system"]),
        "prompt_sha256": _sha(shadow["candidate_prompt"]),
        "response_quality_measured": False,
        "verified_knowledge": False,
        "execution_authorized": False,
        "promotion_allowed": False,
    }
