"""Deterministic recovery tests; not a physical-device calibration."""

import json
import tempfile
import unittest
from pathlib import Path

from pv29_adaptive_rest import AdaptiveRest
from runner_metabolic_lab import RunnerMetabolicLab
from triade.models.android_native_provider import MODEL_SHA


def resources():
    return {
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


class AdaptiveRestTests(unittest.TestCase):
    def test_pressure_and_discontinuity(self):
        gate = AdaptiveRest()
        good = resources()
        gate.complete(0, 45, discarded=False)
        self.assertEqual(gate.deadline, 45)
        self.assertFalse(gate.review(5, good))
        self.assertFalse(gate.review(5, good))
        self.assertEqual(gate.samples, 1)
        self.assertFalse(gate.review(4, good))
        self.assertEqual(gate.samples, 0)
        self.assertFalse(gate.review(40, good))
        self.assertFalse(gate.review(45, {**good, "ramMiB": 3000}))
        self.assertEqual(gate.deadline, 60)
        self.assertFalse(gate.review(50, good))
        self.assertFalse(gate.review(55, good))
        self.assertFalse(gate.review(60, good))
        self.assertTrue(gate.review(65, good))
        gate.complete(65, 2, discarded=True)
        self.assertEqual(gate.deadline, 125)
        self.assertFalse(gate.review(70, {**good, "ageMillis": 5001}))
        self.assertFalse(gate.review(75, {**good, "thermal": 1}))
        self.assertFalse(gate.review(125, good))
        self.assertFalse(gate.snapshot(125)["execution_authorized"])

    def test_runner_waits_for_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reading = resources()
            state = {"now": 0.0}
            calls = []

            def transport(system, prompt, limit):
                calls.append(limit)
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": (
                            '{"tone":"friendly"}' if limit == 32 else "Hola, amigo."
                        ),
                        "generated_tokens": 8,
                        "prompt_tokens": 100,
                    }
                )

            lab = RunnerMetabolicLab(
                transport=transport,
                permitted=lambda: True,
                foreground_pending=lambda: False,
                read_resources=lambda: reading.copy(),
                runs_dir=root / "runs",
                db_path=root / "lab.sqlite3",
                config_path=root / "missing.yml",
                clock=lambda: state["now"],
                adaptive_rest=True,
            )
            try:
                first = lab.step("Hola")
                self.assertEqual(first["run_status"], "ok")
                self.assertEqual(calls, [32, 64])
                self.assertEqual(first["recovery"]["remaining_minimum_ms"], 15000)
                for now in (0, 5, 10, 15):
                    state["now"] = now
                    self.assertEqual(lab.step("Hola")["reason"], "adaptive_rest")
                self.assertEqual(calls, [32, 64])
                state["now"] = 20
                second = lab.step("Hola")
                self.assertEqual(second["run_status"], "ok")
                self.assertEqual(calls, [32, 64, 32, 64])
            finally:
                lab.close()
            print("PV29_ADAPTIVE_REST_PASS hysteresis=true native=false")
