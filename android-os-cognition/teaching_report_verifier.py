"""Offline verification of a laboratory report, not proof of native provenance."""

from __future__ import annotations

import json
from pathlib import Path

from teaching_receipt_candidate import digest, evaluate, protocol

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


def verify(path: Path, *, expected_report_digest: str):
    with path.open("rb") as stream:
        raw = stream.read(1048577)
    if len(raw) > 1048576:
        raise ValueError("report exceeds budget")
    report = json.loads(raw)
    if digest(report) != expected_report_digest:
        raise ValueError("report anchor mismatch")
    plan = protocol()
    if report["protocol"] != plan or report["status"] != "MEASURED":
        raise ValueError("protocol or status mismatch")
    if report["native_calls"] != 48 or report["production_activated"] is not False:
        raise ValueError("invalid scope")
    scope = report["scope"]
    if scope != {"profile": "synthetic-lab", "candidate": "native-context-transfer"}:
        raise ValueError("foreign scope")
    receipt = report["receipt"]
    lesson = {
        **scope,
        "protocol_sha": digest(plan),
        "lesson": plan["lesson"],
        "irrelevant": plan["irrelevant"],
    }
    if digest(lesson) != report["lesson_anchor"]:
        raise ValueError("lesson anchor mismatch")
    if digest({**scope, "receipt": receipt}) != report["receipt_anchor"]:
        raise ValueError("receipt anchor mismatch")
    if receipt["backend"] != "llama.cpp-android-jni":
        raise ValueError("unexpected backend label")
    for row in receipt["rows"]:
        for key, maximum in (
            ("tokens", 16),
            ("prompt_tokens", 512),
            ("duration_ns", 1200000000000),
        ):
            if type(row[key]) is not int or not 1 <= row[key] <= maximum:
                raise ValueError("invalid measurement")
        if row["error"] is not None:
            raise ValueError("failed observation")
    result = evaluate(
        receipt, expected_digest=digest(receipt), expected_model_sha=MODEL_SHA
    )
    if result != report["evaluation"]:
        raise ValueError("reported evaluation mismatch")
    return {
        "evaluation": result,
        "integrity_checked": True,
        "native_provenance_certified": False,
    }
