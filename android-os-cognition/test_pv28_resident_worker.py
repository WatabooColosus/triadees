"""Test staged resident worker publication and revocation, not live service auth."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from metabolic_continuity import tick
from pv29_rest_ledger import RestLedger
from resident_mission import execute
from resident_qualia import process as observe_qualia
from resident_runner import process as runner_process
from resident_worker import process


class Host:
    def __init__(self):
        self.permitted = True
        self.publish_allowed = False
        self.foreground = False
        self.reading = {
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

    def allowed(self):
        return self.permitted

    def foregroundPending(self):
        return self.foreground

    def readResources(self):
        return json.dumps(self.reading)

    def metabolicSensors(self):
        return '{"ram_available_mb":4096,"thermal":0}'

    def publishObservation(self, staged, target):
        if not self.publish_allowed:
            self.permitted = False
            return False
        os.replace(staged, target)
        return True


class ResidentWorkerTests(unittest.TestCase):
    def test_publication_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            host = Host()
            cycle = tick(root, host)
            self.assertEqual(cycle["status"], "PASS")
            mission = execute(root, cycle["cycle_id"])
            self.assertEqual(mission["status"], "PASS")
            mission["cycle_id"] = cycle["cycle_id"]
            self.assertEqual(
                process(root, mission, host.reading, host)["reason"], "qualia_required"
            )
            self.assertEqual(
                observe_qualia(root, mission, host.reading)["status"], "PASS"
            )
            ledger = RestLedger(root / "runner-rest.json")
            try:
                ledger.begin()
                blocked = process(root, mission, host.reading, host)
                self.assertEqual(
                    blocked["reason"], "shared_metabolism:inflight_or_interrupted"
                )
                self.assertFalse((root / "worker-observations").exists())
                ledger.finish(60)
            finally:
                ledger.close()
            denied = process(root, mission, host.reading, host)
            self.assertEqual(denied["reason"], "publication_denied")
            self.assertEqual(list((root / "worker-observations").rglob("*.json")), [])
            host.permitted = True
            host.publish_allowed = True
            first = process(root, mission, host.reading, host)
            self.assertEqual(first["status"], "PASS")
            self.assertFalse(first["reused"])
            self.assertEqual(first["model_calls"], 0)
            again = process(root, mission, host.reading, host)
            self.assertEqual(again, {**first, "reused": True})
            runner = runner_process(root, mission, host.reading, host)
            self.assertEqual(runner["status"], "PASS", runner)
            self.assertTrue(runner["canonical_runner"])
            self.assertFalse(runner["full_runner"])
            self.assertEqual(runner["model_calls"], 0)
            self.assertTrue(runner["database_consistency"])
            self.assertEqual(
                runner_process(root, mission, host.reading, host),
                {**runner, "reused": True},
            )
            host.foreground = True
            self.assertEqual(
                runner_process(root, mission, host.reading, host)["status"], "PAUSED"
            )
            host.foreground = False
            receipt = next((root / "runner-observations").rglob("*.json"))
            receipt.write_text("{}")
            self.assertEqual(
                runner_process(root, mission, host.reading, host)["reason"],
                "invalid_receipt",
            )
            print("PV47_RESIDENT_RUNNER_PASS rules=true full=false replay_safe=true")
            host.reading["ageMillis"] = 5001
            self.assertEqual(
                process(root, mission, host.reading, host)["reason"], "resources"
            )
            host.reading["ageMillis"] = 0
            self.assertEqual(
                process(root, {**mission, "task_id": "../bad"}, host.reading, host)[
                    "reason"
                ],
                "invalid_mission",
            )
            host.foreground = True
            self.assertEqual(
                process(root, mission, host.reading, host)["status"], "PAUSED"
            )
            host.foreground = False
            path = next((root / "worker-observations").rglob("*.json"))
            path.write_text("{}")
            self.assertEqual(
                process(root, mission, host.reading, host)["reason"], "invalid_receipt"
            )
            path.write_text("{")
            self.assertEqual(
                process(root, mission, host.reading, host)["reason"], "invalid_receipt"
            )
            (root / "runner-rest.json").write_text("{")
            self.assertEqual(
                process(root, mission, host.reading, host)["reason"],
                "shared_metabolism:invalid_rest_ledger",
            )
            print("PV29_COORDINATION_PASS inflight=true observe_only=true")
            print("PV28_RESIDENT_WORKER_PASS staged=true replay=true production=false")
            print("PV28_WORKER_HARDENING_PASS stale=true malformed=true")
