"""Bounded context and output rejection in the shared Runner probe."""

import json
import tempfile
import unittest
from pathlib import Path

from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)

from triade.core.runner import TriadeRunner
from triade.db import connection_metrics, sqlite3


class RunnerContextTests(unittest.TestCase):
    def test_context_excludes_blocked_runs_and_rejects_leaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            baseline = connection_metrics()["open_connections"]
            prompts = []
            answers = iter(
                [
                    '{"tone":"friendly"}',
                    "Podemos revisar la continuidad.",
                    '{"tone":"friendly"}',
                    "Hola continuidad",
                    '{"tone":"neutral"}',
                    "context summary: internal details",
                    '{"tone":"friendly"}',
                    "La continuidad se puede revisar.",
                ]
            )

            def transport(system, prompt, limit):
                prompts.append((system, prompt, limit))
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": next(answers),
                        "generated_tokens": 8,
                        "prompt_tokens": 100,
                    }
                )

            runner = TriadeRunner(
                runs_dir=root / "runs",
                db_path=db,
                config_path=root / "missing.yml",
                use_ollama=False,
                local_only=True,
                isolated_cycle=True,
                isolated_inference=True,
                injected_model_client=AndroidNativeProvider(transport),
                shared_model=MODEL,
            )
            options = {
                "source": "synthetic_lab",
                "semantic_recall_enabled": False,
                "propose_neurons": False,
            }
            try:
                results = [runner.run("Hola continuidad", **options) for _ in range(4)]
                self.assertEqual(
                    [item["status"] for item in results],
                    ["ok", "blocked", "blocked", "ok"],
                )
                for item in results[1:]:
                    packet = json.loads(
                        (Path(item["run_path"]) / "input.json").read_text()
                    )
                    receipt = packet["context"]["compact_context_receipt"]
                    self.assertEqual(receipt["selected_run_id"], results[0]["run_id"])
                    self.assertLessEqual(receipt["context_bytes"], 320)
                self.assertFalse(results[2]["central_model"]["ok"])
                self.assertNotIn("context summary", results[2]["response"])
                self.assertEqual(len(prompts), 8)
                self.assertIn("Preguntas anteriores recuperadas", prompts[7][1])
                self.assertNotIn("context summary", prompts[7][1])
                self.assertTrue(
                    all(item["trace"]["status"] == "verified" for item in results)
                )
            finally:
                runner.close()
            with sqlite3.connect(db) as conn:
                stored = conn.execute("SELECT content FROM episodic_memory").fetchall()
                self.assertFalse(any("context summary" in row[0] for row in stored))
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_RUNNER_CONTEXT_PASS recall=1 rejected=2 native=false")
