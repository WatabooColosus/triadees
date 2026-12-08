"""Reopen a canonical synthetic Runner cycle across independent interpreters."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from triade.core.runner_isolated_recovery import recover_isolated_cycle
from triade.db import connection_metrics, sqlite3

SCRIPT = """
import json, sys
from pathlib import Path
from unittest.mock import patch
from triade.core.runner import TriadeRunner
from triade.db import connection_metrics
root=Path(sys.argv[1])
baseline=connection_metrics()["open_connections"]
with patch("socket.socket.connect", side_effect=AssertionError("network")), patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
    runner=TriadeRunner(runs_dir=root/"runs", db_path=root/"lab.sqlite3",
        config_path=root/"missing.yml", use_ollama=False, local_only=True,
        isolated_cycle=True)
    try:
        result=runner.run("Hola continuidad", source="synthetic_lab",
            semantic_recall_enabled=False, propose_neurons=False)
    finally:
        runner.close()
assert connection_metrics()["open_connections"] == baseline
print(json.dumps(result))
"""


class RunnerRecoveryTests(unittest.TestCase):
    def test_independent_processes_and_artifact_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            baseline = connection_metrics()["open_connections"]

            def execute():
                return json.loads(
                    subprocess.check_output(
                        [sys.executable, "-S", "-c", SCRIPT, tmp],
                        cwd=tmp,
                        text=True,
                        timeout=30,
                    )
                )

            first = execute()
            second = execute()
            first_path = Path(first["run_path"])
            second_path = Path(second["run_path"])
            self.assertNotEqual(first["run_id"], second["run_id"])
            for path in (first_path, second_path):
                result = recover_isolated_cycle(db, path)
                self.assertEqual(result["status"], "recovered")
                self.assertFalse(result["authenticated"])
                self.assertFalse(result["learning_admitted"])
            memory = json.loads((second_path / "memory.json").read_text())
            self.assertIn(
                first["run_id"],
                [row["run_id"] for row in memory["episodic_matches"]],
            )
            crystal = json.loads((second_path / "crystal.json").read_text())
            self.assertGreaterEqual(crystal["history_window"], 1)
            artifact = first_path / "output.json"
            original = artifact.read_text()
            tampered = json.loads(original)
            tampered["response"] = "changed"
            artifact.write_text(json.dumps(tampered))
            with self.assertRaisesRegex(ValueError, "artifact mismatch"):
                recover_isolated_cycle(db, first_path)
            artifact.write_text(original)
            trace_file = first_path / "triadic_cycle_trace.json"
            original_trace = trace_file.read_text()
            trace = json.loads(original_trace)
            trace["causal_references"] = {}
            trace_file.write_text(json.dumps(trace))
            with self.assertRaisesRegex(ValueError, "incomplete causal"):
                recover_isolated_cycle(db, first_path)
            trace_file.write_text(original_trace)
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE episodic_memory SET content='changed' WHERE run_id=?",
                    (first["run_id"],),
                )
            with self.assertRaisesRegex(ValueError, "database evidence"):
                recover_isolated_cycle(db, first_path)
            self.assertEqual(
                recover_isolated_cycle(db, second_path)["status"], "recovered"
            )
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print(
                "PV27_RUNNER_RECOVERY_PASS restart=true learning=false production=false"
            )
