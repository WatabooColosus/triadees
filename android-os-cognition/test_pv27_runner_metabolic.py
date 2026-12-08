"""Resource fences, rest and recovery of synthetic shared-inference turns."""

import json
import tempfile
import unittest
from pathlib import Path

from runner_metabolic_lab import RunnerMetabolicLab
from triade.models.android_native_provider import MODEL_SHA

from triade.core.runner_isolated_recovery import recover_isolated_cycle
from triade.db import connection_metrics


class RunnerMetabolicTests(unittest.TestCase):
    def test_guarded_turns_rest_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            baseline = connection_metrics()["open_connections"]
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
            state = {"time": 0.0, "foreground": False, "revoke": False}
            calls = []

            def transport(system, prompt, limit):
                calls.append(limit)
                state["time"] += 0.25
                if state["revoke"]:
                    state["foreground"] = True
                answer = '{"tone":"friendly"}' if limit == 32 else "Hola, ¿cómo estás?"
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

            lab = RunnerMetabolicLab(
                transport=transport,
                permitted=lambda: True,
                foreground_pending=lambda: state["foreground"],
                read_resources=lambda: reading.copy(),
                runs_dir=root / "runs",
                db_path=db,
                config_path=root / "missing.yml",
                clock=lambda: state["time"],
            )
            try:
                reading["ramMiB"] = 2000
                self.assertEqual(lab.step("Hola")["status"], "DEFERRED")
                self.assertEqual(calls, [])
                reading["ramMiB"] = 4096
                good = lab.step("Hola")
                self.assertEqual(good["status"], "COMPLETED")
                self.assertEqual(good["run_status"], "ok")
                self.assertEqual(good["model_calls"], 2)
                self.assertEqual(good["elapsed_ms"], 500)
                self.assertEqual(good["rest_remaining_ms"], 15000)
                self.assertEqual(lab.step("Hola")["reason"], "rest")
                self.assertEqual(calls, [32, 64])
                state["time"] += 15
                state["revoke"] = True
                revoked = lab.step("Hola")
                self.assertEqual(revoked["status"], "DISCARDED")
                self.assertEqual(revoked["run_status"], "blocked")
                self.assertEqual(revoked["reason"], "foreground")
                self.assertEqual(calls, [32, 64, 32])
                for item in (good, revoked):
                    restored = recover_isolated_cycle(db, Path(item["run_path"]))
                    self.assertEqual(restored["scope"], "synthetic_shared_inference")
                    self.assertFalse(restored["native_execution_attested"])
                    self.assertFalse(restored["learning_admitted"])
            finally:
                lab.close()
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_RUNNER_METABOLIC_PASS rest=true discard=true native=false")
