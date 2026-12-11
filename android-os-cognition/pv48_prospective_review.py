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


def resident_review(directory, host, decision, feedback, key):
    """Read-only session observation under existing authority, never promotion."""
    from pv33_activity_gate import assess
    from pv35_resident_central import direct
    from pv35_resident_crystal import restore
    from pv36_resident_feedback import evidence_key, reusable

    def ready():
        return (
            assess(host, "symbolic")["status"] == "REVIEW_READY"
            and direct(directory, host) == decision
            and evidence_key(directory, decision) == key
        )

    if not reusable(feedback, key) or not ready():
        raise ValueError("prospective authority or evidence changed")
    prior = feedback.get("prospective")
    if isinstance(prior, dict):
        body = {k: v for k, v in prior.items() if k != "comparison_sha256"}
        if (
            digest(body) == prior.get("comparison_sha256")
            and body.get("scope") == "pv48_symbolic_reference_comparison"
            and body.get("candidate_id") == feedback["candidate_id"]
            and body.get("model_calls") == 0
            and all(
                body.get(flag) is False
                for flag in ("learning_admitted", "promotion_allowed", "production")
            )
        ):
            return feedback, True
        raise ValueError("invalid advisory comparison cache")
    calls = int(host.getCalls())
    crystal = restore(directory, directory, host, feedback["candidate_id"])
    if crystal["crystal_sha256"] != feedback["crystal_sha256"]:
        raise ValueError("prospective crystal identity mismatch")
    report = review(directory, feedback["candidate_id"])
    if not ready() or int(host.getCalls()) != calls:
        raise ValueError("prospective authority or evidence changed")
    body = {k: v for k, v in feedback.items() if k != "feedback_sha256"}
    body["prospective"] = report
    return {**body, "feedback_sha256": digest(body)}, False
