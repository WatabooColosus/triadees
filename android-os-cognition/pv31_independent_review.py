"""Offline evidence reviewer. Never invokes a model or grants competence."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from echo_evaluation import HELD_OUT

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
CURRICULUM_SHA = "671b29a119cbce450ff73d9ab1c7144a838dbee00a9cb8673d214a6831eedb3a"
PHASES = ("baseline", "assisted", "unassisted_repeat")
STEPS = [(case[0], phase) for case in HELD_OUT for phase in PHASES]
EXPECTED = {case[0]: case[3] for case in HELD_OUT}


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return sha256(raw.encode("utf-8")).hexdigest()


def cpu_receipt_valid(call):
    """Legacy fixed CPU profile; optional backend claims must not contradict it."""
    return (
        all(
            type(call.get(key)) is int
            for key in ("cpu_threads", "gpu_layers", "context")
        )
        and (call["cpu_threads"], call["gpu_layers"], call["context"]) == (2, 0, 1024)
        and call.get("execution_backend", "cpu") == "cpu"
        and call.get("offload_observed", False) is False
    )


def verify(evidence):
    receipts = evidence["receipts"]
    calls = evidence["native_calls"]
    if (
        evidence["status"] != "COMPLETE"
        or evidence["scope"] != "pv31_isolated_native_curriculum"
        or evidence["model"] != "qwen2.5:0.5b"
        or evidence["model_sha256"] != MODEL_SHA
        or evidence["curriculum_sha256"] != CURRICULUM_SHA
        or evidence["cases_sha256"] != digest(HELD_OUT)
        or evidence["steps"] != [list(step) for step in STEPS]
        or evidence["completed"] != 24
        or len(receipts) != 24
        or len(calls) != 24
        or evidence["receipts_sha256"] != digest(receipts)
        or evidence["scope_released"] is not True
        or any(
            evidence.get(flag) is not False
            for flag in (
                "production",
                "native_execution_attested",
                "physical_device_verified",
                "learning_admitted",
                "promotion_allowed",
            )
        )
    ):
        raise ValueError("invalid cohort contract")
    scores = {phase: {"correct": 0, "unscorable": 0} for phase in PHASES}
    outcomes = {}
    for index, (receipt, item) in enumerate(zip(receipts, calls, strict=True)):
        case, phase = STEPS[index]
        report = receipt["report"]
        call = item["native_call"]
        raw = call["synthetic_answer"]
        if not isinstance(raw, str) or not 1 <= len(raw.encode("utf-8")) <= 4096:
            raise ValueError("invalid answer")
        label = raw.strip().casefold()
        observed = {"si": True, "sí": True, "no": False}.get(label)
        passed = observed is EXPECTED[case]
        if (
            item["index"] != index
            or item["receipt_sha256"] != digest(receipt)
            or receipt["status"] != "MEASURED"
            or receipt["transport_calls"] != 1
            or receipt["recovery"]["status"] != "REST"
            or report["case_id"] != case
            or report["phase"] != phase
            or report["expected"] is not EXPECTED[case]
            or report["observed"] is not observed
            or report["passed"] is not passed
            or report["status"] != ("unscorable" if observed is None else "scored")
            or report["answer_sha256"] != sha256(raw.encode("utf-8")).hexdigest()
            or report["curriculum_sha256"]
            != (CURRICULUM_SHA if phase == "assisted" else None)
            or report["generation_ok"] is not True
            or report["weights_updated"] is not False
            or report["learning_demonstrated"] is not False
            or report["promotion_allowed"] is not False
            or call["role"] != "educator"
            or call["status"] != "PASS"
            or call["model_sha256"] != MODEL_SHA
            or not cpu_receipt_valid(call)
            or type(call["generated_tokens"]) is not int
            or not 1 <= call["generated_tokens"] <= 8
            or type(call["prompt_tokens"]) is not int
            or not 1 <= call["prompt_tokens"] <= 512
            or report["generated_tokens"] != call["generated_tokens"]
            or report["prompt_tokens"] != call["prompt_tokens"]
            or any(
                receipt.get(flag) is not False
                for flag in (
                    "production",
                    "native_execution_attested",
                    "learning_admitted",
                    "promotion_allowed",
                )
            )
        ):
            raise ValueError(f"invalid measurement at index {index}")
        scores[phase]["correct"] += int(passed)
        scores[phase]["unscorable"] += int(observed is None)
        outcomes.setdefault(case, {})[phase] = passed
    for score in scores.values():
        score["total"] = len(HELD_OUT)
        score["accuracy"] = score["correct"] / len(HELD_OUT)
    regressions = [
        case
        for case, row in outcomes.items()
        if row["baseline"] and not row["unassisted_repeat"]
    ]
    transient = [
        case
        for case, row in outcomes.items()
        if not row["baseline"] and row["assisted"] and not row["unassisted_repeat"]
    ]
    rubric = (
        scores["unassisted_repeat"]["correct"] == len(HELD_OUT)
        and not regressions
        and not any(score["unscorable"] for score in scores.values())
    )
    return {
        "scope": "pv31_offline_evidence_review",
        "status": "evidence_consistent",
        "input_sha256": digest(evidence),
        "scores": scores,
        "regression_ids": regressions,
        "transient_assistance_ids": transient,
        "rubric_passed": rubric,
        "model_calls": 0,
        "learning_demonstrated": False,
        "promotion_allowed": False,
        "physical_device_verified": False,
        "native_attestation_independent": False,
    }


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.stat().st_size > 1048576:
        raise ValueError("evidence exceeds budget")
    result = verify(json.loads(path.read_text(encoding="utf-8")))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
