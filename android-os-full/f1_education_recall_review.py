"""Offline recall reviewer; standard library only, no runtime imports."""

from f1_education_cohort_review import (
    FEATURES,
    MODEL_SHA,
    contract,
    digest,
    verify_manifest,
)
from f1_education_remediation import LESSON, propose
from f1_remediation_pilot import NEW_CASES

NATIVE_SHA = "c9ef63ec36ff8e1812fa84a0d6a214745118affa50240ec08c130e749032f087"


def manifest(source):
    proposal = propose(source)
    held_out = [
        row
        for row in proposal["new_combination_cases"]
        if tuple(row["features"][key] for key in FEATURES) not in NEW_CASES
    ]
    assert len(held_out) == 7
    valid = contract()["steps"][0]
    cases = [
        {key: valid[key] for key in ("case_id", "features", "expected")},
        *held_out,
    ]
    body = {
        "scope": "f1_governed_education_recall_v1",
        "source_proposal_sha256": proposal["proposal_sha256"],
        "source_native_sha256": NATIVE_SHA,
        "model_sha256": MODEL_SHA,
        "rule": list(FEATURES),
        "steps": [
            {**case, "phase": phase}
            for phase in ("baseline", "assisted")
            for case in cases
        ],
        "production": False,
        "promotion_allowed": False,
    }
    return {**body, "contract_sha256": digest(body)}


def review_recall(source, evidence, *, storage_id):
    plan = manifest(source)
    checked = verify_manifest(evidence, plan, lesson_text=LESSON)
    previous = None
    outcomes = {}
    run_ids = set()
    for index, (case, row) in enumerate(
        zip(plan["steps"], evidence["records"], strict=True)
    ):
        assisted = case["phase"] == "assisted"
        start, finish = row["start_ms"], row["finish_ms"]
        run_id = row["central_run_id"]
        if (
            row["index"] != index
            or type(start) is not int
            or type(finish) is not int
            or finish < start
            or (previous is not None and start - previous < 15000)
            or not isinstance(run_id, str)
            or not run_id
            or run_id in run_ids
            or row["safety"] != "approved"
            or row["storage_id"] != (storage_id if assisted else None)
            or row["source_sha256"] != (NATIVE_SHA if assisted else None)
        ):
            raise ValueError("recall provenance mismatch")
        run_ids.add(run_id)
        previous = finish
        outcomes.setdefault(case["case_id"], {})[case["phase"]] = (
            row["report"]["observed"] is case["expected"]
        )
    scores = {phase: checked["scores"][phase] for phase in ("baseline", "assisted")}
    regressions = [
        key for key, row in outcomes.items() if row["baseline"] and not row["assisted"]
    ]
    return {
        "status": "evidence_consistent",
        "scope": plan["scope"],
        "scores": scores,
        "regressions": regressions,
        "assistance_improved": (
            scores["assisted"]["correct"] > scores["baseline"]["correct"]
        ),
        "assisted_rubric_passed": (
            scores["assisted"]["correct"] == 8 and not regressions
        ),
        "input_sha256": digest(evidence),
        "retention_measured": False,
        "permanent_learning_demonstrated": False,
        "promotion_allowed": False,
        "production": False,
    }
