"""Offline comparative review of the existing candidate retention measurement.

Exact string equality is a symbolic reference, not the unassisted Qwen baseline.
Neither comparison nor repeated observations grant production admission.
"""

from pv31_independent_review import digest
from pv32_retention import CASES_NEW, _score, measure


def compare(measurement):
    correct = _score(measurement)
    rows = []
    for case, candidate_correct in zip(CASES_NEW, correct, strict=True):
        case_id, question, answer, expected = case
        reference_correct = (question == answer) is expected
        rows.append(
            {
                "case_id": case_id,
                "reference_correct": reference_correct,
                "candidate_correct": candidate_correct,
            }
        )
    result = {
        "scope": "pv48_symbolic_reference_comparison",
        "candidate_id": measurement["candidate_id"],
        "measurement_sha256": measurement["measurement_sha256"],
        "total": len(rows),
        "reference_correct": sum(row["reference_correct"] for row in rows),
        "candidate_correct": sum(correct),
        "regressions": sum(
            row["reference_correct"] and not row["candidate_correct"] for row in rows
        ),
        "rows": rows,
        "reference": "exact_string_equality_not_model_baseline",
        "model_baseline_measured": False,
        "independent_restart_verified": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "model_calls": 0,
    }
    return {**result, "comparison_sha256": digest(result)}


def review(directory, candidate_id):
    return compare(measure(directory, candidate_id))
