"""Exercise real task leases and evidence, with synthetic resource readings."""

import json
import tempfile
import unittest
from pathlib import Path

from metabolic_continuity import tick
from pv26_resident_maintenance import ResidentMaintenanceTurn
from triade.runtime.task_leases import AutonomousTaskStore


class Sensors:
    def metabolicSensors(self):
        return json.dumps({"ram_available_mb": 3072, "thermal": 0})


def resources():
    return {
        "ramMiB": 3072,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
        "ageMillis": 0,
    }


class ResidentMaintenanceTests(unittest.TestCase):
    def test_persistent_mission_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())
            self.assertEqual(cycle["status"], "PASS")
            allowed = False

            def create():
                return ResidentMaintenanceTurn(
                    root,
                    cycle["cycle_id"],
                    permitted=lambda: allowed,
                    foreground_pending=lambda: False,
                    read_resources=resources,
                )

            runner = create()
            self.assertEqual(runner.step()["reason"], "permit")
            self.assertFalse((root / "mission-artifacts").exists())
            allowed = True
            first = runner.step()
            self.assertTrue(first["mission_verified"], first)
            mission = first["mission"]
            self.assertFalse(mission["reused"])
            self.assertFalse(first["runner_connected"])
            self.assertEqual(runner.step()["status"], "IDLE")
            second = create().step()
            self.assertTrue(second["mission_verified"], second)
            self.assertTrue(second["mission"]["reused"])
            self.assertEqual(second["mission"]["task_id"], mission["task_id"])
            self.assertEqual(
                second["mission"]["artifact_sha256"], mission["artifact_sha256"]
            )
            store = AutonomousTaskStore(root / "metabolic.sqlite3")
            task = store.get(mission["task_id"])
            self.assertEqual(task["attempt"], 1)
            self.assertEqual(task["status"], "completed")
            Path(task["result_ref"]).unlink()
            missing = create().step()
            self.assertFalse(missing["mission_verified"])
            self.assertEqual(
                missing["mission"]["reason"], "completed_evidence_missing"
            )

    def test_callback_return_is_not_mission_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = ResidentMaintenanceTurn(
                tmp,
                999,
                permitted=lambda: True,
                foreground_pending=lambda: False,
                read_resources=resources,
            )
            result = runner.step()
            self.assertEqual(result["status"], "DISPATCHED")
            self.assertEqual(result["jobs"][0]["status"], "ok")
            self.assertFalse(result["mission_verified"])
            self.assertEqual(result["mission"]["reason"], "missing_metabolic_cycle")

    def test_revocation_at_handler_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())
            self.assertEqual(cycle["status"], "PASS")
            permits = iter((True, True, False))
            runner = ResidentMaintenanceTurn(
                root,
                cycle["cycle_id"],
                permitted=lambda: next(permits),
                foreground_pending=lambda: False,
                read_resources=resources,
            )
            result = runner.step()
            self.assertFalse(result["mission_verified"])
            self.assertEqual(result["mission"]["reason"], "admission_changed")
            self.assertFalse((root / "mission-artifacts").exists())
