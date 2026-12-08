"""Bounded functional assessment over existing independently keyed cases.

Host laboratory only. A callback is not an attestation of hardware execution.
Never promote an answer, change a model, or claim general factual accuracy.
"""

from __future__ import annotations

import hashlib
import json

from triade.neurons.functional_evidence import CASES_BY_ID, assess_answer

VERSION = "pv21-knowledge-probe-v1"
# Fixed held-out evaluation scope for this laboratory; not a curriculum.
CASE_IDS = ("vis2", "vis4", "vis5", "py2", "py4", "py5", "adb2", "adb4", "adb5")


def evaluate(run_case):
    """Run each exact question once; keys never enter the callback arguments."""
    rows = []
    for case_id in CASE_IDS:
        case = CASES_BY_ID[case_id]
        row = {
            "case_id": case_id,
            "domain": case.domain,
            "question_sha256": hashlib.sha256(case.question.encode()).hexdigest(),
            "status": "unavailable",
            "score": None,
        }
        try:
            result = run_case(case.question)
            if (
                isinstance(result, dict)
                and result.get("status") == "ok"
                and result.get("provider") == "llama.cpp-android-jni"
                and result.get("native_generation") is True
                and result.get("trace_integrity") == "verified"
                and isinstance(result.get("response"), str)
                and 0 < len(result["response"].encode()) <= 4096
            ):
                assessment = assess_answer(case_id, result["response"])
                row.update(
                    status="pass" if assessment["pass"] else "fail",
                    score=assessment["score"],
                    answer_digest=assessment["answer_digest"],
                    rubric=assessment["rubric"],
                )
        except Exception as exc:  # noqa: BLE001 - isolate failed probe execution
            # Record only exception class, not potentially private messages.
            row["reason"] = type(exc).__name__
        rows.append(row)
    counts = {
        s: sum(r["status"] == s for r in rows)
        for s in ("pass", "fail", "unavailable")
    }
    report = {
        "version": VERSION,
        "scope": "fixed_text_functional_cases_only",
        "cases": rows,
        "counts": counts,
        "coverage": (counts["pass"] + counts["fail"]) / len(CASE_IDS),
        "accuracy_all_cases": counts["pass"] / len(CASE_IDS),
        "hardware_execution_attested": False,
        "general_knowledge_certified": False,
        "learning_certified": False,
        "promotion_authorized": False,
    }
    report["sha256"] = hashlib.sha256(
        json.dumps(report, sort_keys=True).encode()
    ).hexdigest()
    return report
