"""PV30.5: interpret measured education as operational Qualia hypotheses."""

import json
from hashlib import sha256

from pv30_creator_lab import read_candidate
from pv30_trainer_lab import read_formation
from worker_education_cohort import review_cohort

from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter


def interpret_education(educator):
    """Derive bounded needs from receipts, without altering mood or memory."""
    base = {
        "scope": "pv30_educational_qualia",
        "learning_admitted": False,
        "promotion_allowed": False,
        "state_written": False,
        "execution_authorized": False,
        "native_execution_attested": False,
    }
    lab = educator.plan
    if not lab._allowed() or educator.probe._check() is not None:
        return {**base, "status": "deferred"}
    candidate = read_candidate(lab)
    formation = read_formation(lab)
    review = review_cohort(educator, candidate["proposal_task_id"])
    if review["status"] != "complete":
        return {
            **base,
            "status": "incomplete",
            "missing_case_ids": review["missing_case_ids"],
        }
    if [row["case_id"] for row in review["cases"]] != formation["held_out_case_ids"]:
        raise ValueError("Qualia curriculum identity mismatch")
    needs = []
    if any(score["unscorable"] for score in review["scores"].values()):
        needs.append("investigate_unscorable_measurements")
    if review["regression_ids"]:
        needs.append("investigate_regressions")
    if review["transient_assistance_ids"]:
        needs.append("investigate_assistance_dependency")
    if (
        review["scores"]["unassisted_repeat"]["accuracy"]
        < formation["minimum_accuracy"]
    ):
        needs.append("refine_curriculum")
    if not needs:
        needs.append("request_independent_verification")
    observation = {
        "candidate_id": candidate["candidate_id"],
        "curriculum_sha256": formation["curriculum_sha256"],
        "cohort_sha256": review["sha256"],
        "scores": review["scores"],
        "regression_ids": review["regression_ids"],
        "transient_assistance_ids": review["transient_assistance_ids"],
        "needs": needs,
    }
    encoded = json.dumps(observation, sort_keys=True, allow_nan=False)
    digest = sha256(encoded.encode("utf-8")).hexdigest()
    refs = ["sha256:" + review["sha256"], "sha256:" + digest]
    bundle = QualiaRouter().route(
        NeuronExperience(
            run_id="pv30-qualia-" + digest,
            neuron_type="educator",
            mission=formation["objective"],
            source="pv30_qualia_lab",
            source_type="synthetic_education_cohort",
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
        raise ValueError("Qualia admission contract changed")
    if not lab._allowed() or educator.probe._check() is not None:
        return {**base, "status": "deferred"}
    if read_formation(lab) != formation:
        raise ValueError("formation changed during interpretation")
    if review_cohort(educator, candidate["proposal_task_id"]) != review:
        raise ValueError("cohort changed during interpretation")
    return {
        **base,
        "status": "hypothesis_ready",
        "observation": observation,
        "observation_sha256": digest,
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
            "action": needs[0],
        },
        "storage_status": storage.promotion_status,
    }
