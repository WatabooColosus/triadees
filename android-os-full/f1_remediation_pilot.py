"""Frozen evidence-bound pilot; contextual assistance is not persistent learning."""

from f1_education_cohort_review import (
    FEATURES,
    MODEL_SHA,
    contract,
    digest,
    verify_manifest,
)
from f1_education_remediation import LESSON, propose

PHASES = ("baseline", "assisted", "unassisted_repeat")
NEW_CASES = (
    (False, False, True, True),
    (True, False, False, True),
    (True, False, True, False),
    (True, True, False, False),
)


def manifest(evidence):
    proposal = propose(evidence)
    original = {row["case_id"]: row for row in contract()["steps"]}
    new = {
        tuple(row["features"][key] for key in FEATURES): row
        for row in proposal["new_combination_cases"]
    }
    cases = [
        {
            "case_id": key,
            "features": original[key]["features"],
            "expected": original[key]["expected"],
        }
        for key in ("valid", "transfer-receipt")
    ]
    cases.extend(new[values] for values in NEW_CASES)
    body = {
        "scope": "f1_receipt_remediation_pilot_v1",
        "source_proposal_sha256": proposal["proposal_sha256"],
        "model_sha256": MODEL_SHA,
        "rule": list(FEATURES),
        "lesson_sha256": digest(LESSON),
        "steps": [{**case, "phase": phase} for phase in PHASES for case in cases],
        "remaining_new_cases": 7,
        "promotion_allowed": False,
        "production": False,
    }
    return {**body, "contract_sha256": digest(body)}


def review(source, evidence):
    plan = manifest(source)
    result = verify_manifest(evidence, plan, lesson_text=LESSON)
    previous_finish = None
    counts = {phase: 0 for phase in PHASES}
    for index, (step, row) in enumerate(
        zip(plan["steps"], evidence["records"], strict=True)
    ):
        start, finish = row["start_ms"], row["finish_ms"]
        if (
            row["index"] != index
            or type(start) is not int
            or type(finish) is not int
            or finish < start
            or (previous_finish is not None and start - previous_finish < 15000)
        ):
            raise ValueError("pilot recovery evidence mismatch")
        previous_finish = finish
        if step["expected"] is False and row["report"]["observed"] is True:
            counts[step["phase"]] += 1
    scores = result["scores"]
    return {
        **result,
        "false_acceptances": counts,
        "assistance_improved": (
            scores["assisted"]["correct"] > scores["baseline"]["correct"]
        ),
        "assisted_rubric_passed": (
            scores["assisted"]["correct"] == 6 and counts["assisted"] == 0
        ),
        "retention_rubric_passed": result["rubric_passed"],
        "remaining_new_cases": 7,
        "permanent_learning_demonstrated": False,
    }
