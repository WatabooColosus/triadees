"""Read-only joint review of curriculum and transfer evidence."""

import json
import re
import sys
from pathlib import Path

from pv31_independent_review import CURRICULUM_SHA, MODEL_SHA, digest
from pv31_independent_review import verify as verify_curriculum
from pv31_transfer_review import verify as verify_transfer


def review(curriculum, transfer, source_commit):
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("invalid source commit")
    educated = verify_curriculum(curriculum)
    generalized = verify_transfer(transfer)
    scores = educated["scores"]
    needs = []
    if any(row["unscorable"] for row in scores.values()):
        needs.append("improve_answer_contract")
    if educated["regression_ids"]:
        needs.append("investigate_regressions")
    if educated["transient_assistance_ids"]:
        needs.append("reduce_assistance_dependency")
    if not educated["rubric_passed"]:
        needs.append("refine_curriculum")
    if not generalized["rubric_passed"]:
        needs.append("investigate_transfer_errors")
    if not needs:
        needs.append("independent_physical_and_retention_validation")
    report = {
        "scope": "pv31_integral_offline_review",
        "status": "evidence_consistent",
        "source_commit_claimed": source_commit,
        "model_sha256": MODEL_SHA,
        "curriculum_sha256": CURRICULUM_SHA,
        "curriculum_review_sha256": digest(educated),
        "transfer_review_sha256": digest(generalized),
        "curriculum_evidence_sha256": educated["input_sha256"],
        "transfer_evidence_sha256": generalized["input_sha256"],
        "measurements_reviewed": 36,
        "scores": scores,
        "transfer_accuracy": generalized["accuracy"],
        "transfer_unscorable": generalized["unscorable"],
        "regression_ids": educated["regression_ids"],
        "transient_assistance_ids": educated["transient_assistance_ids"],
        "transfer_failed_ids": [
            row["case_id"] for row in generalized["outcomes"] if not row["passed"]
        ],
        "rubrics_passed": (
            educated["rubric_passed"] and generalized["rubric_passed"]
        ),
        "proposed_needs": needs,
        "disposition": "candidate_only",
        "model_calls": 0,
        "weights_updated": False,
        "learning_admitted": False,
        "learning_demonstrated": False,
        "promotion_allowed": False,
        "production": False,
        "physical_device_verified": False,
        "native_attestation_independent": False,
        "source_commit_authenticated": False,
    }
    return {**report, "review_sha256": digest(report)}


def _load(filename):
    path = Path(filename)
    if path.stat().st_size > 1048576:
        raise ValueError("evidence exceeds budget")
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    result = review(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
