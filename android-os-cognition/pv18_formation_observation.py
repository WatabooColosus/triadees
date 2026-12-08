"""Read-only formation proposals from bounded, account-scoped runtime metadata."""

from __future__ import annotations

import json
from collections import Counter
from uuid import uuid4

from teaching_receipt_candidate import digest

from triade.core.central import Central
from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.core.hypothalamus import Hypothalamus
from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_trainer import NeuronTrainer
from triade.neurons.curriculum import operational_curriculum

WINDOW = 128
MIN_OCCURRENCES = 3
_MISSIONS = {
    "response_echo": "Diagnosticar y evaluar respuestas que repiten la entrada.",
    "stale_context_response": (
        "Diagnosticar contaminación de contexto y validar respuestas independientes."
    ),
    "native_generation_unverified": (
        "Auditar fallos repetibles de generación sin inventar respuestas."
    ),
    "verification_failed": (
        "Evaluar fallos repetibles de verificación de respuestas locales."
    ),
}


def observe(con, owner: str, *, registry_path=None) -> dict:
    """Only inspect operational metadata, never question or answer text."""
    setting = con.execute(
        "SELECT enabled FROM memory_auto_settings WHERE owner=?", (owner,)
    ).fetchone()
    base = {
        "scope": "account_runtime_metadata_only",
        "window_limit": WINDOW,
        "minimum_occurrences": MIN_OCCURRENCES,
        "registered": False,
        "activated": False,
        "central_authorized": False,
        "learning_admitted": False,
        "native_calls": 0,
        "production_activated": False,
    }
    if setting is not None and setting[0] != 1:
        return {**base, "status": "PAUSED", "candidates": [], "observed": 0}
    rows = con.execute(
        "SELECT t.id,t.status,CASE WHEN length(CAST(t.evidence AS BLOB))<=16384 "
        "THEN t.evidence ELSE '{}' END FROM turns t "
        "JOIN conversations c ON c.id=t.conversation "
        "WHERE c.owner=? AND t.status IN ('completed','blocked') "
        "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id) "
        "ORDER BY t.rowid DESC LIMIT ?",
        (owner, WINDOW),
    ).fetchall()
    counts: Counter[str] = Counter()
    references: dict[str, list[str]] = {}
    for turn_id, status, raw in rows:
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("scope") != "mobile_cognitive_slice":
            continue
        retry = data.get("context_retry")
        reason = data.get("reason") if status == "blocked" else None
        if isinstance(retry, dict) and retry.get("attempts") == 2:
            reason = retry.get("reason")
        if isinstance(reason, str) and reason in _MISSIONS:
            counts[reason] += 1
            references.setdefault(reason, []).append(
                digest({"turn": turn_id, "evidence": data, "status": status})
            )
    candidates = []
    reuse_reviews = []
    deferred = []
    for reason, occurrences in sorted(counts.items()):
        if occurrences < MIN_OCCURRENCES:
            continue
        run_id = uuid4().hex
        input_packet = InputPacket(
            user_input=_MISSIONS[reason],
            source="operational_diagnostic",
            run_id=run_id,
        )
        signals = SignalPacket(run_id, "learning", "neutral", "low", "low")
        signals, modulation = Hypothalamus.preview_operational_need(
            signals,
            occurrences=occurrences,
            evidence_refs=sorted(set(references[reason])),
        )
        memory = MemoryPacket(run_id, confidence=0.0)
        crystal = Crystal().regulate(signals, memory)
        decision = Central(model_client=None).plan_learning_candidate(
            input_packet,
            signals,
            memory,
            crystal,
            need=_MISSIONS[reason],
            evidence_refs=sorted(set(references[reason])),
            registry_path=registry_path,
            capability_name="pv18-" + reason.replace("_", "-"),
            capability_domain="mobile_cognition",
            capability_trigger="repeated:" + reason,
        )
        feedback = Hypothalamus.review_learning_proposal(signals, decision)
        decision["hypothalamus_modulation"] = modulation
        decision["hypothalamus_feedback"] = feedback
        if not decision["proposal_allowed"]:
            deferred.append({"reason": reason, "central_plan": decision})
            continue
        lookup = decision["capability_lookup"]
        if lookup["status"] in {"compatible_definition", "existing_requires_review"}:
            reuse_reviews.append({"reason": reason, "central_plan": decision})
            continue
        spec = NeuronCreator().create(
            name="pv18-" + reason.replace("_", "-"),
            mission=_MISSIONS[reason],
            domain="mobile_cognition",
            triggers=["repeated:" + reason],
            inputs_allowed=["operational_metadata"],
            outputs_allowed=["diagnostic_proposal"],
            success_metrics=["independent_held_out_accuracy", "no_safety_regression"],
            evidence_required=["runtime_receipts", "independent_behavior_tests"],
            risk_level="low",
        )
        evaluation = NeuronTrainer().evaluate(spec)
        candidates.append(
            {
                "reason": reason,
                "occurrences": occurrences,
                "spec": spec.to_dict(),
                "structural_assessment": evaluation.to_dict(),
                "behavior_certified": False,
                "central_plan": decision,
                "source_authentication": "not_verified",
                "educator_executed": False,
                "education_curriculum": operational_curriculum(reason),
            }
        )
    return {
        **base,
        "status": "PASS",
        "observed": len(rows),
        "counts": dict(counts),
        "candidates": candidates,
        "reuse_reviews": reuse_reviews,
        "deferred": deferred,
    }
