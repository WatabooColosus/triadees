"""Restart and exclusive ownership tests for the opt-in metabolic ledger."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pv29_adaptive_rest import AdaptiveRest
from pv29_rest_ledger import RestLedger
from runner_metabolic_lab import RunnerMetabolicLab
from test_pv29_adaptive_rest import resources
from triade.models.android_native_provider import MODEL_SHA


class RestLedgerTests(unittest.TestCase):
    def test_interruption_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "rest.json"
            child = subprocess.run(
                [
                    sys.executable,
                    "-S",
                    "-c",
                    (
                        "import os,sys; from pv29_rest_ledger import RestLedger;"
                        " ledger=RestLedger(sys.argv[1]); ledger.begin(); os._exit(17)"
                    ),
                    str(path),
                ],
                check=False,
                timeout=15,
            )
            self.assertEqual(child.returncode, 17)
            ledger = RestLedger(path)
            try:
                self.assertEqual(ledger.record["state"], "inflight")
                with self.assertRaises(BlockingIOError):
                    RestLedger(path)
                gate = AdaptiveRest()
                ledger.restore(gate, 0)
                self.assertEqual(gate.deadline, 120)
                self.assertFalse(gate.review(5, resources()))
                self.assertFalse(gate.review(120, resources()))
                ledger.finish(60)
            finally:
                ledger.close()
            reopened = RestLedger(path)
            try:
                gate = AdaptiveRest()
                reopened.restore(gate, 1)
                self.assertEqual(gate.deadline, 61)
            finally:
                reopened.close()
            path.write_text("{")
            with self.assertRaises(ValueError):
                RestLedger(path)

    def test_runner_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / "rest.json"
            state = {"now": 0.0}
            calls = []

            def transport(system, prompt, limit):
                calls.append(limit)
                self.assertEqual(json.loads(path.read_text())["state"], "inflight")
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

            def open_runner():
                return RunnerMetabolicLab(
                    transport=transport,
                    permitted=lambda: True,
                    foreground_pending=lambda: False,
                    read_resources=resources,
                    runs_dir=root / "runs",
                    db_path=root / "lab.sqlite3",
                    config_path=root / "missing.yml",
                    clock=lambda: state["now"],
                    adaptive_rest=True,
                    rest_ledger_path=path,
                )

            first = open_runner()
            try:
                result = first.step("Hola")
                self.assertEqual(result["run_status"], "ok")
                self.assertTrue(result["recovery"]["durable_across_restart"])
                self.assertEqual(json.loads(path.read_text())["state"], "rest")
                with self.assertRaises(BlockingIOError):
                    open_runner()
            finally:
                first.close()

            state["now"] = 1
            second = open_runner()
            try:
                for now in (1, 6, 11, 16):
                    state["now"] = now
                    self.assertEqual(second.step("Hola")["reason"], "adaptive_rest")
                self.assertEqual(calls, [32, 64])
                state["now"] = 21
                self.assertEqual(second.step("Hola")["run_status"], "ok")
                self.assertEqual(calls, [32, 64, 32, 64])
            finally:
                second.close()
            print("PV29_REST_LEDGER_PASS restart=true exclusive=true native=false")
