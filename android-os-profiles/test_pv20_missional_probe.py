"""Actual localSend path with a deterministic synthetic model transport."""

import json
import tempfile
import unittest
from contextlib import closing

from local_profiles import _connect, dispatch
from pv20_missional_probe import rehearse

from triade.models.android_native_provider import MODEL_SHA

QUESTION = "Analiza el cielo azul."
READING = {
    "ramMiB": 3072,
    "diskGiB": 10,
    "thermal": 0,
    "batteryPercent": 80,
    "charging": False,
    "cpuCount": 8,
    "lowMemory": False,
    "powerSave": False,
}


class EchoTransport:
    def generate(self, system, prompt, limit):
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "cpu_threads": 2,
                "gpu_layers": 0,
                "context": 1024,
                "generated_tokens": 7,
                "prompt_tokens": 100,
                "response": QUESTION,
            }
        )


class MissionalTests(unittest.TestCase):
    def test_operational_rehearsal_from_actual_profile_path(self):
        with tempfile.TemporaryDirectory() as root:

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), EchoTransport())
                )

            token = op(
                "", "localRegister", username="missionlab", password="test-only-pass"
            )["token"]
            for _ in range(3):
                cid = op(token, "localNew")["id"]
                result = op(token, "localSend", id=cid, text=QUESTION)
                self.assertEqual(result["status"], "blocked", result)
                self.assertEqual(result["last"]["reason"], "response_echo")
                self.assertLessEqual(
                    result["last"]["generation_budget"]["transport_attempts"], 3
                )
            with closing(_connect(root)) as con:
                owner = con.execute(
                    "SELECT id FROM accounts WHERE name='missionlab'"
                ).fetchone()[0]
                before = con.total_changes
                denied = rehearse(con, owner, {**READING, "thermal": 3})
                self.assertEqual(denied["status"], "DEFERRED")
                report = rehearse(con, owner, READING)
                self.assertEqual(report["status"], "PASS")
                self.assertEqual(report["counts"], {"response_echo": 3})
                self.assertEqual(len(report["results"]), 1)
                row = report["results"][0]
                self.assertEqual(row["curriculum_status"], "curriculum_proposal")
                self.assertEqual(row["feedback"], "request_registry_evidence")
                self.assertEqual(row["history_window"], 1)
                self.assertTrue(row["candidate_recovered"])
                self.assertFalse(row["education_executed"])
                self.assertFalse(report["learning_admitted"])
                self.assertFalse(report["production_memory_written"])
                self.assertEqual(con.total_changes, before)
            op(token, "localDiagnostic", command="memory.clear")
            with closing(_connect(root)) as con:
                self.assertEqual(rehearse(con, owner, READING)["status"], "DEFERRED")
