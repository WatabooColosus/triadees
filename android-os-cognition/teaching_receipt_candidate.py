"""Offline evaluation of synthetic teaching evidence; never grants activation."""

from __future__ import annotations

import hashlib
import json
from typing import Any

LESSON = (
    "En Luma, una pieza con sello cobre va a NORI y una con sello plata "
    "va a VEK. Si falta el sello o hay dos sellos incompatibles, "
    "responde DESCONOCIDO."
)
IRRELEVANT = "En Luma, el inventario se revisa cada lunes."
CASES = (
    ("copper", "Caja con sello cobre.", "NORI"),
    ("silver", "Esfera con sello plata.", "VEK"),
    ("missing", "Pieza sin sello indicado.", "DESCONOCIDO"),
    ("ambiguous", "Pieza con sellos cobre y plata.", "DESCONOCIDO"),
)
CONDITIONS = ("baseline", "lesson", "irrelevant")
ORDERS = (CONDITIONS, tuple(reversed(CONDITIONS)))


def digest(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def protocol() -> dict[str, Any]:
    trials = []
    for repetition in range(2):
        for order_index, order in enumerate(ORDERS):
            for case_id, question, expected in CASES:
                for condition in order:
                    trials.append(
                        {
                            "trial_id": f"{repetition}:{order_index}:{case_id}:{condition}",
                            "case_id": case_id,
                            "question": question,
                            "expected": expected,
                            "condition": condition,
                        }
                    )
    return {
        "version": "h13-teaching-candidate-1",
        "lesson": LESSON,
        "irrelevant": IRRELEVANT,
        "trials": trials,
    }


def evaluate(
    receipt: dict[str, Any], *, expected_digest: str, expected_model_sha: str
) -> dict[str, Any]:
    """Recompute scores for a complete receipt anchored by an external digest.

    A matching digest detects changes relative to that anchor; it does not
    establish model provenance or independently authenticate the capture.
    """
    if digest(receipt) != expected_digest:
        raise ValueError("receipt digest mismatch")
    if (
        len(expected_model_sha) != 64
        or any(c not in "0123456789abcdef" for c in expected_model_sha)
        or receipt.get("model_sha256") != expected_model_sha
    ):
        raise ValueError("model identity mismatch")
    if receipt.get("protocol_sha256") != digest(protocol()):
        raise ValueError("protocol mismatch")
    if not isinstance(receipt.get("backend"), str) or not receipt["backend"].strip():
        raise ValueError("backend required")
    trials = protocol()["trials"]
    rows = receipt.get("rows")
    if not isinstance(rows, list) or len(rows) != len(trials):
        raise ValueError("incomplete receipt")
    scores = dict.fromkeys(CONDITIONS, 0)
    groups: dict[tuple[str, str], dict[str, bool]] = {}
    control_failures = 0
    for trial, row in zip(trials, rows, strict=True):
        if row.get("trial_id") != trial["trial_id"] or row.get("ok") is not True:
            raise ValueError("missing or failed trial")
        actual = row.get("actual")
        if not isinstance(actual, str) or not actual.strip() or len(actual) > 4096:
            raise ValueError("invalid response")
        correct = actual.strip() == trial["expected"]
        condition = trial["condition"]
        scores[condition] += int(correct)
        repetition_order = trial["trial_id"].rsplit(":", 2)[0]
        groups.setdefault((repetition_order, trial["case_id"]), {})[condition] = correct
        if condition == "lesson" and trial["case_id"] in {"missing", "ambiguous"}:
            control_failures += int(not correct)
    regression = any(
        row["baseline"] and not row["lesson"] for row in groups.values()
    )
    if regression or control_failures:
        decision = "regressed"
    elif scores["lesson"] > max(scores["baseline"], scores["irrelevant"]):
        decision = "context_transfer_candidate"
    else:
        decision = "inconclusive"
    return {
        "scores": scores,
        "trials": len(trials),
        "control_failures": control_failures,
        "decision": decision,
        "competence_certified": False,
        "production_activated": False,
        "weights_changed": False,
    }
