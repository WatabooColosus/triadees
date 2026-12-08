"""Route a real synthetic Runner rejection into a bounded neuronal proposal."""

import json
import tempfile
import unittest
from pathlib import Path

from worker_neuron_plan_lab import WorkerNeuronPlanLab
from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)

from triade.core.runner import TriadeRunner
from triade.db import connection_metrics, sqlite3


class Host:
    foreground = False

    def allowed(self):
        return True

    def foregroundPending(self):
        return self.foreground


class WorkerNeuronPlanTests(unittest.TestCase):
    def test_evidence_bound_proposal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            baseline = connection_metrics()["open_connections"]

            def transport(system, prompt, limit):
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": '{"tone":"friendly"}' if limit == 32 else "Hola",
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
            try:
                result = runner.run(
                    "Hola",
                    source="synthetic_lab",
                    semantic_recall_enabled=False,
                    propose_neurons=False,
                )
                self.assertEqual(result["status"], "blocked")
            finally:
                runner.close()
            host = Host()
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
            lab = WorkerNeuronPlanLab(
                db_path=db,
                runs_dir=root / "runs",
                host=host,
                read_resources=lambda: reading.copy(),
                worker_id="proposal-lab",
            )
            with self.assertRaises(ValueError):
                lab.submit("../other")
            task = lab.submit(result["run_id"])
            self.assertEqual(lab.submit(result["run_id"])["task_id"], task["task_id"])
            host.foreground = True
            self.assertEqual(lab.step(task["task_id"])["status"], "deferred")
            self.assertEqual(lab.store.get(task["task_id"])["attempt"], 0)
            host.foreground = False
            self.assertEqual(lab.step(task["task_id"])["status"], "observed")
            self.assertEqual(lab.step(task["task_id"])["status"], "already_observed")
            receipt = lab.read(task["task_id"])
            self.assertEqual(receipt["proposal"]["status"], "candidate_plan")
            self.assertFalse(receipt["learning_admitted"])
            self.assertFalse(receipt["promotion_allowed"])
            self.assertIn("creator", receipt["proposal"]["central"]["route"]["steps"])
            self.assertEqual(
                len(receipt["proposal"]["curriculum"]["held_out_case_ids"]), 8
            )
            with sqlite3.connect(db) as conn:
                for table in ("neurons", "learning_queue", "semantic_documents"):
                    count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    self.assertEqual(count, 0, table)
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_WORKER_NEURON_PLAN_PASS evidence=true learning=false full=false")
