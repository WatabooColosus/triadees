"""Repeated synthetic turns with real Linux host resource measurements."""

import json
import resource
import tempfile
import time
import unittest
from pathlib import Path

from runner_metabolic_lab import RunnerMetabolicLab
from triade.models.android_native_provider import MODEL_SHA

from triade.core.runner_isolated_recovery import recover_isolated_cycle
from triade.db import connection_metrics, sqlite3


class RunnerStabilityTests(unittest.TestCase):
    def test_repeated_turns_and_resource_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            reading = {
                "ramMiB": 4096,
                "diskGiB": 10,
                "thermal": 0,
                "batteryPercent": 80,
                "charging": False,
                "cpuCount": 8,
                "lowMemory": False,
                "powerSave": False,
                "ageMillis": 0,
            }
            state = {"now": 0.0, "permit": True, "revoke": False}
            calls = 0

            def transport(system, prompt, limit):
                nonlocal calls
                calls += 1
                if state["revoke"] and limit == 64:
                    state["permit"] = False
                    raise RuntimeError("simulated transport failure on revocation")
                answer = (
                    '{"tone":"friendly"}'
                    if limit == 32
                    else "Podemos revisar el registro."
                )
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": answer,
                        "generated_tokens": 8,
                        "prompt_tokens": 100,
                    }
                )

            baseline = connection_metrics()["open_connections"]
            fd_before = len(list(Path("/proc/self/fd").iterdir()))
            lab = RunnerMetabolicLab(
                transport=transport,
                permitted=lambda: state["permit"],
                foreground_pending=lambda: False,
                read_resources=lambda: reading.copy(),
                runs_dir=root / "runs",
                db_path=db,
                config_path=root / "missing.yml",
                clock=lambda: state["now"],
            )
            run_ids = set()
            durations = []
            try:
                for cycle in range(12):
                    state["now"] += 15
                    reading["thermal"] = 3
                    self.assertEqual(lab.step("Hola registro")["status"], "DEFERRED")
                    reading["thermal"] = 0
                    state["revoke"] = cycle in (4, 8)
                    started = time.perf_counter()
                    result = lab.step("Hola registro")
                    durations.append((time.perf_counter() - started) * 1000)
                    expected = "DISCARDED" if state["revoke"] else "COMPLETED"
                    self.assertEqual(result["status"], expected, result)
                    self.assertEqual(result["model_calls"], 2)
                    self.assertEqual(
                        result["run_status"],
                        "blocked" if state["revoke"] else "ok",
                    )
                    run_ids.add(result["run_id"])
                    recovered = recover_isolated_cycle(db, Path(result["run_path"]))
                    self.assertFalse(recovered["learning_admitted"])
                    self.assertFalse(recovered["native_execution_attested"])
                    self.assertEqual(lab.step("Hola registro")["reason"], "rest")
                    state["permit"] = True
                    self.assertEqual(
                        connection_metrics()["open_connections"], baseline + 1
                    )
            finally:
                lab.close()
            self.assertEqual(len(run_ids), 12)
            self.assertEqual(calls, 24)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
                for table, expected in (
                    ("runs", 12),
                    ("episodic_memory", 12),
                    ("verification_reports", 12),
                    ("learning_queue", 0),
                ):
                    count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    self.assertEqual(count, expected, table)
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            fd_delta = len(list(Path("/proc/self/fd").iterdir())) - fd_before
            self.assertEqual(fd_delta, 0)
            print(
                json.dumps(
                    {
                        "scope": "linux_host_synthetic_transport",
                        "cycles": 12,
                        "model_calls": calls,
                        "revoked": 2,
                        "max_cycle_ms": round(max(durations), 2),
                        "mean_cycle_ms": round(sum(durations) / len(durations), 2),
                        "process_peak_rss_kib": resource.getrusage(
                            resource.RUSAGE_SELF
                        ).ru_maxrss,
                        "fd_delta": fd_delta,
                        "open_connection_delta": (
                            connection_metrics()["open_connections"] - baseline
                        ),
                        "native_execution_attested": False,
                    },
                    sort_keys=True,
                )
            )
            print("PV27_RUNNER_STABILITY_PASS cycles=12 revoked=2 native=false")
