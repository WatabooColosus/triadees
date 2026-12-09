"""Aggregate the fixed eight-case educational cohort without learning claims."""

import hashlib
import json

from echo_evaluation import HELD_OUT
from worker_education_lab import PHASES

from triade.db import sqlite3


def review_cohort(educator, proposal_id):
    """Read only observed, identity-bound receipts. Never substitute predictions."""
    rows = []
    missing = []
    with sqlite3.connect(
        educator.plan.db.resolve().as_uri() + "?mode=ro", uri=True
    ) as conn:
        # Do not scan the complete task queue: each key is unique and indexed.
        for case_id, _, _, expected in HELD_OUT:
            task = conn.execute(
                "SELECT task_id,status FROM autonomous_tasks WHERE idempotency_key=?",
                (f"education:{proposal_id}:{case_id}:unassisted_repeat",),
            ).fetchone()
            if task is None or task[1] != "observed":
                missing.append(case_id)
                continue
            receipt = educator._receipt(task[0])
            if (
                receipt["source"]["proposal_id"] != proposal_id
                or receipt["source"]["case_id"] != case_id
            ):
                raise ValueError("cohort identity mismatch")
            review = educator.review(task[0])
            reports = review["reports"]
            rows.append(
                {
                    "case_id": case_id,
                    "expected": expected,
                    "final_task_id": task[0],
                    "measurements": {
                        phase: {
                            "observed": report["observed"],
                            "passed": report["passed"],
                            "answer_sha256": report["answer_sha256"],
                        }
                        for phase, report in zip(PHASES, reports, strict=True)
                    },
                }
            )
    total = len(HELD_OUT)
    scores = {}
    for phase in PHASES:
        values = [row["measurements"][phase] for row in rows]
        correct = sum(value["passed"] for value in values)
        unscorable = sum(value["observed"] is None for value in values)
        scores[phase] = {
            "correct": correct,
            "unscorable": unscorable,
            "expected_cases": total,
            "accuracy": correct / total if not missing else None,
        }

    def passed(row, phase):
        return row["measurements"][phase]["passed"]

    regression_ids = [
        row["case_id"]
        for row in rows
        if passed(row, "baseline") and not passed(row, "unassisted_repeat")
    ]
    transient_ids = [
        row["case_id"]
        for row in rows
        if not passed(row, "baseline")
        and passed(row, "assisted")
        and not passed(row, "unassisted_repeat")
    ]
    complete = not missing
    result = {
        "scope": "synthetic_education_cohort",
        "proposal_id": proposal_id,
        "cases_sha256": hashlib.sha256(
            json.dumps(HELD_OUT, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
        "status": "complete" if complete else "incomplete",
        "missing_case_ids": missing,
        "cases": rows,
        "scores": scores,
        "regression_ids": regression_ids,
        "transient_assistance_ids": transient_ids,
        "rubric_passed": (
            complete
            and scores["unassisted_repeat"]["correct"] == total
            and not regression_ids
            and all(score["unscorable"] == 0 for score in scores.values())
        ),
        "native_execution_attested": False,
        "learning_demonstrated": False,
        "promotion_allowed": False,
    }
    result["sha256"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, allow_nan=False).encode("utf-8")
    ).hexdigest()
    return result
