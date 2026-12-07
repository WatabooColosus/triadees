"""Candidate-only Qualia routing for verified synthetic teaching receipts."""

from pathlib import Path

from teaching_receipt import CASES, verify

from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter


def route_receipt(
    path: Path, *, expected_sha: str, candidate_id: int
) -> dict:
    """Do not persist, activate, or establish native provenance here.

    The caller must obtain the digest and candidate identity independently.
    An internally consistent receipt is not proof of real inference.
    """
    receipt = verify(
        path, expected_sha=expected_sha, candidate_id=candidate_id
    )
    if receipt["decision"] != "improved" or not receipt["controls_pass"]:
        return {
            "status": "AUDIT_ONLY",
            "decision": receipt["decision"],
            "bundle": None,
            "production_activated": False,
        }
    ref = "sha256:" + expected_sha
    exp = NeuronExperience(
        run_id="teaching-" + expected_sha,
        neuron_id=candidate_id,
        neuron_type="synthetic_context_transfer",
        source="teaching_receipt_lab",
        source_type="synthetic_teaching_evidence",
        mission="Revisar transferencia contextual experimental.",
        observation=(
            f"Aciertos base {receipt['baseline_correct']}/{len(CASES)}; "
            f"candidato {receipt['candidate_correct']}/{len(CASES)}."
        ),
        extracted_pattern="Resultado favorable en corpus sintético limitado.",
        confidence=0.5,
        usefulness=0.5,
        risk="medium",
        evidence_refs=[ref],
    )
    bundle = QualiaRouter().route(exp)
    if (
        bundle.central_packet.status != "hypothesis"
        or bundle.central_packet.validation_need != "verify_before_use"
        or bundle.storage_packet.promotion_status != "candidate"
        or bundle.storage_packet.verification_status != "unverified"
        or bundle.learning_candidate is not None
    ):
        raise RuntimeError("Qualia candidate-only contract violated")
    return {
        "status": "HYPOTHESIS_ONLY",
        "decision": receipt["decision"],
        "bundle": bundle.to_dict(),
        "production_activated": False,
        "native_provenance_verified": False,
        "competence_certified": False,
    }
