"""Host-only measurements; no Android telemetry or production authorization."""

from __future__ import annotations

import json
import resource
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns

from pv16_learning_ledger import record, recover
from pv16_native_comparison import MODEL_SHA, UNKNOWN, evaluate, protocol, symbolic
from teaching_receipt_candidate import digest


def inference_cost(receipt: dict, *, expected_anchor: str) -> dict:
    """Extract only the costs actually recorded by the native provider."""
    if (
        digest(receipt) != expected_anchor
        or receipt.get("model_sha256") != MODEL_SHA
        or receipt.get("protocol_sha256") != digest(protocol())
        or receipt.get("backend") != "llama.cpp-android-jni"
    ):
        raise ValueError("comparison anchor or identity mismatch")
    rows = receipt["rows"]
    assessment = evaluate(rows)
    costs = {}
    for condition, totals in assessment["cost_totals"].items():
        group = [row for row in rows if row["trial_id"].endswith(":" + condition)]
        costs[condition] = {
            **totals,
            "output_tokens": sum(row["tokens"] for row in group),
            "median_duration_ns": median(row["duration_ns"] for row in group),
            "calls": len(group),
            "cpu_seconds": None,
            "ram_mb": None,
            "battery_percent": None,
            "thermal_status": None,
        }
    return {
        "costs": costs,
        "source": "provider_receipt",
        "capture_authenticated": False,
        "production_authorized": False,
    }


def _sample(operation, count: int) -> dict:
    durations = []
    cpu_start = process_time_ns()
    start = perf_counter_ns()
    for index in range(count):
        tick = perf_counter_ns()
        operation(index)
        durations.append(perf_counter_ns() - tick)
    wall_ns = perf_counter_ns() - start
    cpu_ns = process_time_ns() - cpu_start
    return {
        "operations": count,
        "wall_ns": wall_ns,
        "process_cpu_ns": cpu_ns,
        "median_operation_ns": median(durations),
        "max_operation_ns": max(durations),
    }


def host_benchmark() -> dict:
    """Bounded Linux host experiment, using explicitly synthetic receipts."""
    plan = protocol()
    cases = plan["cases"]
    rows = [
        {
            "trial_id": trial["trial_id"],
            "ok": True,
            "actual": UNKNOWN,
            "tokens": 1,
            "prompt_tokens": 20,
            "duration_ns": 1000,
        }
        for trial in plan["trials"]
    ]
    receipt = {
        "model_sha256": MODEL_SHA,
        "backend": "llama.cpp-android-jni",
        "protocol_sha256": digest(plan),
        "rows": rows,
    }
    anchor = digest(receipt)
    ontology = _sample(lambda index: symbolic(cases[index % len(cases)]), 2400)
    with tempfile.TemporaryDirectory() as root:
        db = Path(root) / "lab.db"
        anchors = []

        def save(index):
            anchors.append(
                record(
                    db,
                    profile="synthetic",
                    candidate=str(index),
                    receipt=receipt,
                    expected_anchor=anchor,
                )
            )

        def load(index):
            result = recover(
                db,
                profile="synthetic",
                candidate=str(index),
                expected_envelope_anchor=anchors[index],
            )
            if result["learning_admitted"]:
                raise RuntimeError("unexpected promotion")

        write = _sample(save, 24)
        read = _sample(load, 24)
        storage_bytes = db.stat().st_size
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_bytes = peak if sys.platform == "darwin" else peak * 1024
    return {
        "source": "host_process_synthetic_benchmark",
        "platform": sys.platform,
        "ontology": ontology,
        "ledger_write": write,
        "ledger_read": read,
        "database_bytes": storage_bytes,
        "process_lifetime_peak_rss_bytes": peak_bytes,
        "model_calls": 0,
        "physical_android": False,
        "production_authorized": False,
        "thermal_status": None,
        "battery_percent": None,
    }


if __name__ == "__main__":
    print(json.dumps(host_benchmark(), indent=2, allow_nan=False))
