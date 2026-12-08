"""Exercise original mobile observation path with synthetic mission input."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from qualia_probe import observe

from triade.core.architecture_contract import architecture_snapshot
from triade.db import sqlite3
from triade.qualia.continuity import ContinuityEngine


class MobileQualiaTests(unittest.TestCase):
    def test_maintenance_observation_regulates_and_recovers_anchor(self):
        with TemporaryDirectory() as folder:
            db = Path(folder) / "qualia.sqlite3"
            report = observe(
                db, {"task_id": "synthetic-task", "artifact_sha256": "a" * 64}
            )
            self.assertEqual(report["status"], "PASS")
            crystal = report["crystal_preview"]
            self.assertTrue(crystal["anchor_recovered"])
            self.assertEqual(crystal["chain_depth"], 1)
            self.assertEqual(crystal["phi_memory"], 0.886)
            self.assertFalse(crystal["identity_updated"])
            self.assertFalse(crystal["cross_task_continuity"])
            self.assertFalse(report["learning_ingested"])
            self.assertFalse(report["stable_promotion"])
            self.assertFalse(report["full_qualia_bus"])
            history = ContinuityEngine(db).get_history(packet_id=crystal["packet_id"])
            self.assertEqual(history[0]["run_id"], "synthetic-task")
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
                self.assertEqual(
                    conn.execute(
                        "SELECT promotion_status FROM qualia_storage_packets"
                    ).fetchone()[0],
                    "candidate",
                )
            self.assertFalse(architecture_snapshot()["runtime_certified"])
