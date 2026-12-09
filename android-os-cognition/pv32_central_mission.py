"""PV32.2: deterministic Central mission proposals, not dispatch authority."""

import json
import sys

from pv31_independent_review import digest
from pv31_integral_review import _load
from pv32_qualia_needs import interpret

# Fixed precedence: repair the measurement contract before changing a method.
POLICY = (
    ("improve_answer_contract", "trainer", "validate_answer_contract"),
    ("investigate_regressions", "educator", "isolate_regression"),
    ("investigate_assisted_performance_drop", "trainer", "compare_formation_methods"),
    ("reduce_assistance_dependency", "trainer", "reduce_context_dependency"),
    ("investigate_absent_unassisted_gain", "trainer", "test_recoverable_knowledge"),
    ("refine_curriculum", "trainer", "refine_curriculum"),
    ("investigate_transfer_errors", "creator", "propose_specialized_capability"),
    (
        "independent_physical_and_retention_validation",
        "independent_verification",
        "validate_physical_retention",
    ),
)


def direct(curriculum, transfer, source_commit):
    hypothesis = interpret(curriculum, transfer, source_commit)
    observation = hypothesis["observation"]
    needs = observation["needs"]
    if not needs or len(set(needs)) != len(needs):
        raise ValueError("invalid needs")
    if set(needs) - {row[0] for row in POLICY}:
        raise ValueError("unsupported need")
    proposals = []
    for need, owner, objective in POLICY:
        if need not in needs:
            continue
        body = {
            "need": need,
            "owner": owner,
            "objective": objective,
            "evidence_sha256": hypothesis["needs_sha256"],
            "priority": len(proposals) + 1,
            "acceptance": {
                "unassisted_accuracy_min": 1.0,
                "transfer_accuracy_min": 1.0,
                "unscorable_max": 0,
                "regressions_max": 0,
                "independent_verification_required": True,
                "fresh_transfer_cases_required": True,
                "retention_check_required": True,
            },
            "execution_authorized": False,
            "learning_admitted": False,
        }
        proposals.append({**body, "mission_id": digest(body)})
    result = {
        "scope": "pv32_central_mission_proposal",
        "status": "candidate_ready",
        "director": "central",
        "source_commit_claimed": source_commit,
        "qualia_needs_sha256": hypothesis["needs_sha256"],
        "source_review_sha256": observation["review_sha256"],
        "selection_policy": "fixed_evidence_bound_precedence_v1",
        "selected_mission": proposals[0],
        "deferred_missions": proposals[1:],
        "next_stage": "formation_review",
        "model_calls": 0,
        "execution_authorized": False,
        "state_written": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "physical_device_verified": False,
        "source_commit_authenticated": False,
    }
    return {**result, "mission_sha256": digest(result)}


if __name__ == "__main__":
    result = direct(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
