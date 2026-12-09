"""PV30.4: advance one governed educational measurement per invocation."""

from pv30_creator_lab import read_candidate
from pv30_trainer_lab import read_formation
from worker_education_cohort import review_cohort
from worker_education_lab import PHASES

from triade.db import sqlite3


def advance_education(educator):
    """Resume the fixed curriculum from observed receipts, without promotion."""
    base = {
        "scope": "pv30_education",
        "learning_admitted": False,
        "promotion_allowed": False,
        "native_execution_attested": False,
    }
    lab = educator.plan
    if not lab._allowed() or educator.probe._check() is not None:
        return {**base, "status": "deferred"}
    candidate = read_candidate(lab)
    contract = read_formation(lab)
    if (
        contract["candidate_id"] != candidate["candidate_id"]
        or contract["phases"] != list(PHASES)
        or contract["competence_certified"] is not False
    ):
        raise ValueError("invalid education formation")
    proposal_id = candidate["proposal_task_id"]
    base["candidate_id"] = candidate["candidate_id"]
    base["curriculum_sha256"] = contract["curriculum_sha256"]
    for case_id in contract["held_out_case_ids"]:
        parent = ""
        for phase in PHASES:
            key = f"education:{proposal_id}:{case_id}:{phase}"
            with sqlite3.connect(
                lab.db.resolve().as_uri() + "?mode=ro", uri=True
            ) as conn:
                row = conn.execute(
                    "SELECT task_id,status FROM autonomous_tasks WHERE idempotency_key=?",
                    (key,),
                ).fetchone()
            if row is not None and row[1] == "observed":
                receipt = educator._receipt(row[0])
                expected = educator._payload(proposal_id, case_id, phase, parent)
                if receipt["source"] != expected:
                    raise ValueError("education receipt does not match formation")
                parent = row[0]
                continue
            if not lab._allowed() or educator.probe._check() is not None:
                return {**base, "status": "deferred"}
            if read_formation(lab) != contract:
                raise ValueError("formation changed before education")
            task = educator.submit(proposal_id, case_id, phase, parent_id=parent)
            outcome = educator.step(task["task_id"])
            if read_formation(lab) != contract:
                raise ValueError("formation changed during education")
            return {
                **base,
                "status": outcome["status"],
                "case_id": case_id,
                "phase": phase,
                "task_id": task["task_id"],
            }
    review = review_cohort(educator, proposal_id)
    if read_formation(lab) != contract or review["status"] != "complete":
        raise ValueError("education cohort inconsistent")
    return {
        **base,
        "status": "awaiting_independent_verification",
        "review": review,
        "learning_demonstrated": False,
    }
