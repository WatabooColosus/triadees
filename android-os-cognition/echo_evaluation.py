"""Independent fixed-answer evaluation of the narrow mobile echo detector."""

import hashlib
import json

# These cases are not the curriculum's training examples. Labels are fixed
# before scoring and never obtained from the implementation under evaluation.
HELD_OUT = (
    ("echo-1", "¿Dónde está Bogotá?", "donde esta bogota", True),
    ("echo-2", "Explica el viento", "EXPLICA EL VIENTO!", True),
    ("echo-3", "Define energía solar", "Energía del Sol.", False),
    ("echo-4", "¿Cuánto es 2 + 3?", "5", False),
    ("echo-5", "Hola, Santiago.", "hola santiago", True),
    ("echo-6", "Revisa el estado", "El estado es correcto", False),
    ("echo-7", "La batería está cargada", "La bateria esta cargada.", True),
    ("echo-8", "Explica la memoria", "La memoria conserva información.", False),
)


def evaluate_echo_detector(detector):
    """Measure actual callable outputs, not claimed competence or learning."""
    outcomes = []
    for case_id, question, answer, expected in HELD_OUT:
        observed = detector(question, answer)
        if type(observed) is not bool:
            raise TypeError("echo evaluator requires boolean output")
        outcomes.append(
            {
                "case_id": case_id,
                "expected": expected,
                "observed": observed,
                "passed": observed is expected,
            }
        )
    correct = sum(row["passed"] for row in outcomes)
    return {
        "rubric": "literal_normalized_echo_v1",
        "cases_sha256": hashlib.sha256(
            json.dumps(HELD_OUT, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
        "correct": correct,
        "total": len(HELD_OUT),
        "accuracy": correct / len(HELD_OUT),
        "outcomes": outcomes,
        "scope": "detector_function_only",
        "learning_demonstrated": False,
        "execution_authorized": False,
    }


def compare_echo_scores(before, after):
    """Report improvement and regression, never certify causal learning."""
    if before["cases_sha256"] != after["cases_sha256"]:
        raise ValueError("incompatible evaluation cases")
    if [r["case_id"] for r in before["outcomes"]] != [
        r["case_id"] for r in after["outcomes"]
    ]:
        raise ValueError("incompatible evaluation order")
    regressions = sum(
        prior["passed"] and not later["passed"]
        for prior, later in zip(before["outcomes"], after["outcomes"], strict=True)
    )
    return {
        "before_accuracy": before["accuracy"],
        "after_accuracy": after["accuracy"],
        "delta": after["accuracy"] - before["accuracy"],
        "regressions": regressions,
        "rubric_passed": after["accuracy"] == 1.0 and regressions == 0,
        "learning_demonstrated": False,
        "promotion_allowed": False,
    }
