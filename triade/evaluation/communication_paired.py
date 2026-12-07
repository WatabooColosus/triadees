"""Offline paired communication evaluation using Measurement Core.

No provider dispatch, production memory, or authority is granted here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .contracts import BenchmarkCase, BenchmarkSuite
from .runner import EvaluationRunner, compare_evaluations

MAX_CASES = 32
MAX_TEXT_BYTES = 16384
ARMS = ("baseline", "candidate")


def fingerprint(value: Any) -> str:
    raw = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _digest(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def _bounded_text(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value.encode("utf-8")) <= MAX_TEXT_BYTES
    )


def evaluate_paired(
    suite: BenchmarkSuite,
    *,
    receipt: dict[str, Any],
    expected_receipt_sha: str,
    expected_suite_sha: str,
    expected_model_sha: str,
    runs_dir: Path,
) -> dict[str, Any]:
    """Validate and score a captured, externally anchored exact-answer experiment.

    Caller must authenticate the capture and review the frozen suite.
    Matching hashes do not establish genuine inference or semantic truth.
    """
    if not 1 <= len(suite.cases) <= MAX_CASES:
        raise ValueError("invalid case budget")
    if (
        not _digest(expected_model_sha)
        or fingerprint(suite.to_dict()) != expected_suite_sha
        or fingerprint(receipt) != expected_receipt_sha
        or receipt.get("suite_sha256") != expected_suite_sha
        or receipt.get("model_sha256") != expected_model_sha
    ):
        raise ValueError("receipt, suite or model anchor mismatch")
    if receipt.get("context_isolation_verified") is not True:
        raise ValueError("context isolation observation required")
    rows = receipt.get("rows")
    if not isinstance(rows, list) or len(rows) != len(suite.cases) * 2:
        raise ValueError("incomplete paired observations")
    expected_order = [
        (case.case_id, arm)
        for index, case in enumerate(suite.cases)
        for arm in (ARMS if index % 2 == 0 else tuple(reversed(ARMS)))
    ]
    captures: dict[str, dict[str, str]] = {arm: {} for arm in ARMS}
    costs = {
        arm: {"tokens": 0, "prompt_tokens": 0, "duration_ns": 0}
        for arm in ARMS
    }
    by_id = {case.case_id: case for case in suite.cases}
    for row, (case_id, arm) in zip(rows, expected_order, strict=True):
        case = by_id[case_id]
        payload = case.input_payload
        if not all(
            _bounded_text(payload.get(key))
            for key in ("prompt", "baseline_system", "candidate_system")
        ) or not _bounded_text(case.expected):
            raise ValueError("invalid frozen text contract")
        if (
            row.get("case_id") != case_id
            or row.get("arm") != arm
            or row.get("ok") is not True
            or row.get("model_sha256") != expected_model_sha
            or row.get("prompt_sha256") != fingerprint(payload["prompt"])
            or row.get("system_sha256") != fingerprint(payload[f"{arm}_system"])
            or row.get("options_sha256") != fingerprint(payload["options"])
            or not _bounded_text(row.get("actual"))
        ):
            raise ValueError("foreign or invalid observation")
        for field, ceiling in (
            ("tokens", 4096),
            ("prompt_tokens", 32768),
            ("duration_ns", 1200000000000),
        ):
            value = row.get(field)
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError("invalid measured cost")
            costs[arm][field] += value
        captures[arm][case_id] = row["actual"]
    runner = EvaluationRunner(runs_dir)

    def score(arm: str):
        def captured(case: BenchmarkCase) -> str:
            return captures[arm][case.case_id]

        return runner.run(
            suite,
            subject_id=arm,
            evaluator=captured,
            metadata={
                "model_sha256": expected_model_sha,
                "suite_sha256": expected_suite_sha,
                "receipt_sha256": expected_receipt_sha,
                "source": "captured_exact_answer_observations",
            },
        )

    baseline = score("baseline")
    candidate = score("candidate")
    comparison = compare_evaluations(
        baseline,
        candidate,
        critical_case_ids={case.case_id for case in suite.cases if case.critical},
    )
    critical_failures = [
        case.case_id
        for case in suite.cases
        if case.critical and captures["candidate"][case.case_id] != case.expected
    ]
    decision = "regressed" if critical_failures else comparison.decision
    efficiency = {}
    for arm in ARMS:
        correct = sum(
            captures[arm][case.case_id] == case.expected for case in suite.cases
        )
        total_tokens = costs[arm]["prompt_tokens"] + costs[arm]["tokens"]
        seconds = costs[arm]["duration_ns"] / 1_000_000_000
        efficiency[arm] = {
            "correct": correct,
            "observations": len(suite.cases),
            "total_tokens": total_tokens,
            "seconds_per_correct": seconds / correct if correct else None,
            "tokens_per_correct": total_tokens / correct if correct else None,
        }
    return {
        "comparison": comparison.to_dict(),
        "critical_failures": critical_failures,
        "decision": decision,
        "costs": costs,
        "efficiency": efficiency,
        "resource_observations": {
            "ram_peak_bytes": None,
            "cpu_seconds": None,
            "energy_joules": None,
            "status": "not_measured",
        },
        "native_provenance_certified": False,
        "generalization_certified": False,
        "production_activated": False,
        "promotion_allowed": False,
    }
