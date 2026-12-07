"""Experimental Qualia adapter; no bus persistence or automatic learning."""

from __future__ import annotations

from pv16_language_candidate import Evidence, interpret
from pv16_ontology_candidate import Rule

from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter

_HINTS = {
    "known": "Verificar procedencia antes de usar la hipótesis.",
    "unknown": "Solicitar evidencia pertinente.",
    "contradictory": "Resolver conflicto de evidencias.",
    "unparsed": "Solicitar una interpretación verificable.",
}


def observe(
    rule: Rule, *, run_id: str, subject: str, evidence: tuple[Evidence, ...]
) -> dict:
    if not run_id.strip():
        raise ValueError("run identity required")
    result = interpret(rule, subject=subject, evidence=evidence)
    status = result["status"]
    hint = _HINTS[status]
    # The source references are not authenticated. Never set high confidence,
    # include raw assertions in prompts, or generate a learning proposal.
    refs = sorted({
        "sha256:" + receipt["text_sha256"] for receipt in result["receipts"]
    })
    experience = NeuronExperience(
        run_id=run_id,
        neuron_type="ontology_candidate",
        mission="Evaluar evidencias ontológicas",
        source="pv16_ontology",
        source_type="ontology_observation",
        observation=f"Estado ontológico: {status}. {hint}",
        confidence=0.0,
        risk="medium" if status == "known" else "high",
        evidence_refs=refs,
    )
    bundle = QualiaRouter().route(experience)
    if (
        bundle.central_packet.validation_need != "verify_before_use"
        or bundle.central_packet.status != "hypothesis"
        or bundle.storage_packet.verification_status != "unverified"
        or bundle.learning_candidate is not None
    ):
        raise RuntimeError("Qualia admission contract changed")
    return {
        "ontology": result,
        "qualia": bundle.to_dict(),
        "candidate_answer": result["answer"],
        "decision_hint": hint,
        "learning_admitted": False,
        "persisted": False,
        "production_activated": False,
    }
