"""Central-directed, evidence-bound candidate missions; host laboratory only."""

import json
from hashlib import sha256

MAX_OBSERVATIONS = 8
NEXT_STAGE = "formation_review"


def direct_next(lab, run_ids):
    """Select one supported observation and obtain its canonical Central plan.

    This director does not create neurons, dispatch education, or grant
    execution. It uses the existing lease-backed observation worker.
    """
    base = {
        "scope": "pv30_synthetic_mission",
        "director": "central",
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
    }
    if (
        not isinstance(run_ids, list)
        or not 1 <= len(run_ids) <= MAX_OBSERVATIONS
        or any(not isinstance(item, str) for item in run_ids)
        or len(set(run_ids)) != len(run_ids)
    ):
        return {**base, "status": "blocked", "reason": "invalid_observation_batch"}
    if not lab._allowed():
        return {**base, "status": "deferred"}
    # Validate every proposed source before enqueueing anything. The existing
    # worker checks the actual recovered Runner trace, not a caller assertion.
    try:
        observations = [lab._evidence(run_id) for run_id in sorted(run_ids)]
    except (OSError, ValueError):
        return {**base, "status": "blocked", "reason": "invalid_observation_evidence"}
    source = observations[0]
    if not lab._allowed():
        return {**base, "status": "deferred"}
    task = lab.submit(source["run_id"])
    progress = lab.step(task["task_id"])
    if progress["status"] not in {"observed", "already_observed"}:
        return {**base, "status": progress["status"]}
    receipt = lab.read(task["task_id"])
    proposal = receipt["proposal"]
    central = proposal["central"]
    route = central["route"]
    steps = route["steps"]
    if (
        not lab._allowed()
        or lab._evidence(source["run_id"]) != source
        or receipt["source"] != source
        or receipt["learning_admitted"] is not False
        or receipt["promotion_allowed"] is not False
        or receipt["native_execution_authorized"] is not False
        or proposal["status"] != "candidate_plan"
        or central["proposal_allowed"] is not True
        or central["capability_reuse_checked"] is not True
        or central["execution_authorized"] is not False
        or route["execution_authorized"] is not False
        or route["evidence_refs"] != [source["evidence_ref"]]
        or len(steps) != 11
        or central["safety"]["status"] != "approved"
        or central["safety"]["human_approval_required"] is not False
        or steps[:2] != ["hypothalamus", "central"]
        or steps[2] not in {"creator", "reuse_capability"}
        or steps[3:]
        != [
            "trainer",
            "educator",
            "independent_verification",
            "central",
            "qualia",
            "crystal_candidate_review",
            "bodega_candidate",
            "hypothalamus",
        ]
    ):
        return {**base, "status": "blocked", "reason": "candidate_contract"}
    encoded = json.dumps(receipt, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return {
        **base,
        "status": "candidate_ready",
        "proposal_task_id": task["task_id"],
        "source_run_id": source["run_id"],
        "evidence_ref": source["evidence_ref"],
        "receipt_sha256": sha256(encoded.encode("utf-8")).hexdigest(),
        "selection_policy": "oldest_lexical_run_first",
        "candidate_route": steps,
        "next_stage": NEXT_STAGE,
        "formation_executed": False,
        "education_executed": False,
        "deferred_observations": len(observations) - 1,
    }
