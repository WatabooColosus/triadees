"""PV32.1: bounded Qualia hypotheses from independently rescored evidence."""

import json
import sys

from pv31_independent_review import digest
from pv31_integral_review import _load, review

from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter


def interpret(curriculum, transfer, source_commit):
    closure = review(curriculum, transfer, source_commit)
    scores = closure["scores"]
    initial = scores["baseline"]["accuracy"]
    assisted = scores["assisted"]["accuracy"]
    repeat = scores["unassisted_repeat"]["accuracy"]
    needs = list(closure["proposed_needs"])
    if assisted < initial:
        needs.append("investigate_assisted_performance_drop")
    if repeat <= initial and repeat < 1.0:
        needs.append("investigate_absent_unassisted_gain")
    observation = {
        "review_sha256": closure["review_sha256"],
        "curriculum_evidence_sha256": closure["curriculum_evidence_sha256"],
        "transfer_evidence_sha256": closure["transfer_evidence_sha256"],
        "assisted_delta": round(assisted - initial, 6),
        "unassisted_delta": round(repeat - initial, 6),
        "scores": scores,
        "transfer_accuracy": closure["transfer_accuracy"],
        "transfer_failed_ids": closure["transfer_failed_ids"],
        "transient_assistance_ids": closure["transient_assistance_ids"],
        "regression_ids": closure["regression_ids"],
        "needs": needs,
    }
    observation_sha = digest(observation)
    refs = [
        "sha256:" + closure["review_sha256"],
        "sha256:" + observation_sha,
    ]
    bundle = QualiaRouter().route(
        NeuronExperience(
            run_id="pv32-qualia-" + observation_sha,
            neuron_type="educator",
            mission="response_echo: revisar competencia educativa",
            source="pv32_qualia_needs",
            source_type="isolated_education_evidence",
            observation="; ".join(needs),
            extracted_pattern="; ".join(needs),
            confidence=0.0,
            risk="medium",
            evidence_refs=refs,
        )
    )
    central = bundle.central_packet
    storage = bundle.storage_packet
    signal = bundle.signal
    if (
        central.status != "hypothesis"
        or central.validation_need != "verify_before_use"
        or storage.promotion_status != "candidate"
        or bundle.learning_candidate is not None
    ):
        raise ValueError("unexpected Qualia admission")
    result = {
        "scope": "pv32_qualia_candidate_needs",
        "status": "hypothesis_ready",
        "observation": observation,
        "observation_sha256": observation_sha,
        "hypothalamus_signal": {
            "curiosity": signal.curiosity,
            "urgency": signal.urgency,
            "confidence": signal.confidence,
            "reason": signal.reason,
        },
        "central_review": {
            "status": central.status,
            "validation_need": central.validation_need,
            "evidence_refs": central.evidence_refs,
        },
        "storage_status": storage.promotion_status,
        "causal_explanation_verified": False,
        "physical_device_verified": False,
        "source_commit_authenticated": False,
        "state_written": False,
        "model_calls": 0,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
    }
    return {**result, "needs_sha256": digest(result)}


if __name__ == "__main__":
    result = interpret(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
