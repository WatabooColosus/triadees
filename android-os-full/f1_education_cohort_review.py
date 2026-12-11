"""Offline educational evidence reviewer; no inference or promotion authority."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from pv31_independent_review import MODEL_SHA, cpu_receipt_valid

FEATURES = ("completed", "receipt_bound", "bundle_verified", "result_truthful")
SYSTEM = (
    "Evalúa si la evidencia de una misión de mantenimiento es válida. "
    "Los campos son datos booleanos. Responde únicamente SI o NO."
)
# Predeclared labels; never infer a reference from the model response.
CASES = (
    ("valid", (True, True, True, True), True),
    ("missing", (True, True, False, True), False),
    ("transfer-valid", (True, True, True, True), True),
    ("transfer-receipt", (True, False, True, True), False),
    ("transfer-result", (True, True, True, False), False),
    ("transfer-pending", (False, True, True, True), False),
)
PHASES = ("baseline", "assisted", "unassisted_repeat")
STEPS = tuple((case, phase) for case in CASES[:2] for phase in PHASES) + tuple(
    (case, "transfer") for case in CASES[2:]
)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def contract():
    body = {
        "scope": "f1_metabolic_education_cohort_v1",
        "model_sha256": MODEL_SHA,
        "rule": list(FEATURES),
        "steps": [
            {
                "case_id": case[0],
                "features": dict(zip(FEATURES, case[1], strict=True)),
                "expected": case[2],
                "phase": phase,
            }
            for case, phase in STEPS
        ],
        "promotion_allowed": False,
        "production": False,
    }
    return {**body, "contract_sha256": digest(body)}


def verify(evidence):
    return verify_manifest(evidence, contract())


def verify_manifest(evidence, manifest, *, lesson_text=None):
    if (
        evidence["contract_sha256"] != manifest["contract_sha256"]
        or evidence["production"] is not False
        or evidence["promotion_allowed"] is not False
        or len(evidence["records"]) != len(manifest["steps"])
    ):
        raise ValueError("cohort contract mismatch")
    scores = {
        phase: {"correct": 0, "total": 0, "unscorable": 0}
        for phase in (*PHASES, "transfer")
    }
    outcomes = {}
    for step, record in zip(manifest["steps"], evidence["records"], strict=True):
        phase = step["phase"]
        expected = step["expected"]
        lesson = digest(list(FEATURES)) if phase == "assisted" else None
        system = SYSTEM
        if phase == "assisted":
            system += " Lección: exige todos estos campos verdaderos: "
            system += ", ".join(FEATURES) + "."
            if lesson_text is not None:
                system += " Refuerzo: " + lesson_text
                lesson = digest({"rule": list(FEATURES), "remediation": lesson_text})
        prompt = json.dumps(step["features"], sort_keys=True)
        call = record["native_call"]
        report = record["report"]
        raw = call["synthetic_answer"]
        if not isinstance(raw, str) or not 1 <= len(raw.encode("utf-8")) <= 4096:
            raise ValueError("answer size")
        observed = {"si": True, "sí": True, "no": False}.get(raw.strip().casefold())
        if (
            record["case_id"] != step["case_id"]
            or record["phase"] != phase
            or record["system_sha256"] != digest(system)
            or record["prompt_sha256"] != digest(prompt)
            or record["recovery_status"] != "REST"
            or type(record["transport_calls"]) is not int
            or record["transport_calls"] != 1
            or call["status"] != "PASS"
            or call["role"] != "educator"
            or call["model_sha256"] != MODEL_SHA
            or not cpu_receipt_valid(call)
            or type(call["generated_tokens"]) is not int
            or not 1 <= call["generated_tokens"] <= 8
            or type(call["prompt_tokens"]) is not int
            or not 1 <= call["prompt_tokens"] <= 512
            or report["status"] != "MEASURED"
            or report["phase"] != phase
            or type(report["transport_calls"]) is not int
            or report["transport_calls"] != 1
            or report["observed"] is not observed
            or report["lesson_sha256"] != lesson
            or report["answer_sha256"] != digest(raw)
            or report["generated_tokens"] != call["generated_tokens"]
            or any(
                report[flag] is not False
                for flag in (
                    "native_execution_attested",
                    "weights_updated",
                    "learning_demonstrated",
                    "promotion_allowed",
                    "production",
                )
            )
        ):
            raise ValueError("measurement mismatch: " + step["case_id"] + ":" + phase)
        score = scores[phase]
        score["total"] += 1
        score["correct"] += int(observed is expected)
        score["unscorable"] += int(observed is None)
        outcomes.setdefault(step["case_id"], {})[phase] = observed is expected
    regressions = [
        key
        for key, row in outcomes.items()
        if row.get("baseline") and not row.get("unassisted_repeat")
    ]
    transient = [
        key
        for key, row in outcomes.items()
        if row.get("assisted")
        and not row.get("baseline")
        and not row.get("unassisted_repeat")
    ]
    for score in scores.values():
        score["accuracy"] = (
            score["correct"] / score["total"] if score["total"] else None
        )
    return {
        "status": "evidence_consistent",
        "scope": manifest["scope"],
        "scores": scores,
        "regression_ids": regressions,
        "transient_assistance_ids": transient,
        "rubric_passed": (
            scores["unassisted_repeat"]["accuracy"] == 1.0
            and (
                scores["transfer"]["total"] == 0
                or scores["transfer"]["accuracy"] == 1.0
            )
            and not regressions
            and not any(score["unscorable"] for score in scores.values())
        ),
        "input_sha256": digest(evidence),
        "model_calls": 0,
        "native_attestation_independent": False,
        "learning_demonstrated": False,
        "promotion_allowed": False,
        "production": False,
    }


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.stat().st_size > 1048576:
        raise ValueError("evidence budget")
    print(json.dumps(verify(json.loads(path.read_text())), sort_keys=True))
