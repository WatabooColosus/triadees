"""Persist a bounded educational cohort as a review candidate, not learned knowledge."""

import json
from hashlib import sha256

from worker_education_cohort import review_cohort
from worker_education_experience import archive_education_review

from triade.core.mobile_neuron_planning import plan_mobile_neuron
from triade.db import sqlite3


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def consolidate_cohort(educator, proposal_id):
    if educator.probe._check() is not None:
        return {"status": "deferred"}
    review = review_cohort(educator, proposal_id)
    if review["status"] != "complete":
        return {"status": "incomplete", "missing": review["missing_case_ids"]}
    chains = []
    for case in review["cases"]:
        result = archive_education_review(educator, case["final_task_id"])
        if result["status"] != "candidate_review":
            return {"status": result["status"], "archived_cases": len(chains)}
        if (
            not result["crystal"]["observation_anchors_matched"]
            or result["learning_admitted"] is not False
            or result["promotion_allowed"] is not False
        ):
            raise ValueError("invalid candidate chain")
        chains.append(
            {"case_id": case["case_id"], "packet_ids": result["packet_ids"]}
        )
    if educator.probe._check() is not None:
        return {"status": "deferred"}
    if review_cohort(educator, proposal_id) != review:
        raise ValueError("cohort changed during consolidation")
    decision = plan_mobile_neuron(
        educator.plan.db,
        evidence_refs=["sha256:" + review["sha256"]],
        reason="response_echo",
    )
    feedback = decision["hypothalamus_feedback"]
    # The disposition is operational metadata, not a new mood or identity.
    if feedback["state_written"] or feedback["learning_admitted"]:
        raise ValueError("unexpected feedback side effect")
    record = {
        "scope": "synthetic_education_candidate",
        "proposal_id": proposal_id,
        "review": review,
        "chains": chains,
        "hypothalamus_feedback": {
            "action": feedback["action"],
            "safety_status": feedback["safety_status"],
            "state_written": False,
        },
        "disposition": (
            "independent_validation_required"
            if review["rubric_passed"]
            else "continue_investigation"
        ),
        "learning_admitted": False,
        "promotion_allowed": False,
        "native_execution_attested": False,
    }
    encoded = _encode(record)
    digest = sha256(encoded.encode("utf-8")).hexdigest()
    if educator.probe._check() is not None:
        return {"status": "deferred"}
    with sqlite3.connect(educator.plan.db) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS synthetic_education_candidates (
            proposal_id TEXT PRIMARY KEY, record_json TEXT NOT NULL,
            record_sha256 TEXT NOT NULL)"""
        )
        conn.execute(
            "INSERT OR IGNORE INTO synthetic_education_candidates VALUES(?,?,?)",
            (proposal_id, encoded, digest),
        )
        row = conn.execute(
            "SELECT record_json,record_sha256 FROM synthetic_education_candidates "
            "WHERE proposal_id=?",
            (proposal_id,),
        ).fetchone()
        if row != (encoded, digest):
            raise ValueError("candidate already exists with different evidence")
    return {"status": "candidate_recorded", "sha256": digest, **record}


def read_candidate(db, proposal_id):
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        row = conn.execute(
            "SELECT record_json,record_sha256 FROM synthetic_education_candidates "
            "WHERE proposal_id=?",
            (proposal_id,),
        ).fetchone()
    if row is None or sha256(row[0].encode("utf-8")).hexdigest() != row[1]:
        raise ValueError("candidate receipt unavailable or inconsistent")
    record = json.loads(row[0])
    if (
        record["scope"] != "synthetic_education_candidate"
        or record["proposal_id"] != proposal_id
        or record["learning_admitted"] is not False
        or record["promotion_allowed"] is not False
    ):
        raise ValueError("invalid candidate scope")
    return record
