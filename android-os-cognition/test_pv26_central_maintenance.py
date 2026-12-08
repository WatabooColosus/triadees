"""Canonical Central/Safety admission against a real fixed maintenance mission."""

import json
import tempfile
import unittest

from metabolic_continuity import tick
from pv26_central_maintenance import review_and_step, supervisor_step_json
from pv26_resident_maintenance import ResidentMaintenanceTurn
from test_pv26_resident_maintenance import Sensors, resources

from triade.core.contracts import CrystalPacket, InputPacket, MemoryPacket, SignalPacket


class CentralMaintenanceTests(unittest.TestCase):
    def test_review_and_execute_only_fixed_scope(self):
        with tempfile.TemporaryDirectory() as root:
            cycle = tick(root, Sensors())["cycle_id"]
            turn = ResidentMaintenanceTurn(
                root,
                cycle,
                permitted=lambda: True,
                foreground_pending=lambda: False,
                read_resources=resources,
            )
            packet = InputPacket(
                "Verificar integridad del registro metabólico.",
                source="trusted_maintenance_host",
            )
            signals = SignalPacket(
                packet.run_id, "maintenance", "neutral", "low", "low"
            )
            memory = MemoryPacket(packet.run_id)
            crystal = CrystalPacket(packet.run_id, q_crystal=0.8)
            wrong = review_and_step(
                turn, packet, signals, MemoryPacket("other"), crystal
            )
            self.assertEqual(wrong["reason"], "cross_run")
            signals.risk = "high"
            denied = review_and_step(turn, packet, signals, memory, crystal)
            self.assertEqual(denied["reason"], "scope_or_risk")
            signals.risk = "low"
            crystal.temporal_status = "critical"
            denied = review_and_step(turn, packet, signals, memory, crystal)
            self.assertEqual(denied["reason"], "central_safety_review")
            crystal.temporal_status = "stable"
            packet.source = "user"
            denied = review_and_step(turn, packet, signals, memory, crystal)
            self.assertEqual(denied["reason"], "scope_or_risk")
            packet.source = "trusted_maintenance_host"
            result = review_and_step(turn, packet, signals, memory, crystal)
            self.assertTrue(result["mission_verified"], result)
            self.assertTrue(result["plan_reviewed"])
            self.assertEqual(result["safety"], "approved")
            self.assertFalse(result["production_activated"])
            self.assertFalse(result["runner_connected"])
            self.assertEqual(
                review_and_step(turn, packet, signals, memory, crystal)["status"],
                "IDLE",
            )


    def test_supervisor_bridge_preserves_verified_mission_contract(self):
        class Host:
            permitted = False

            def allowed(self):
                return self.permitted

            def foregroundPending(self):
                return False

            def readResources(self):
                return json.dumps(resources())

        with tempfile.TemporaryDirectory() as root:
            cycle = tick(root, Sensors())["cycle_id"]
            host = Host()
            denied = json.loads(supervisor_step_json(root, cycle, host))
            self.assertEqual(denied["status"], "PAUSED")
            host.permitted = True
            result = json.loads(supervisor_step_json(root, cycle, host))
            self.assertEqual(result["status"], "PASS", result)
            self.assertTrue(result["central_reviewed"])
            self.assertTrue(result["mission_verified"])
            self.assertFalse(result["runner_connected"])
            self.assertFalse(result["personal_memory_connected"])
            self.assertEqual(result["scope"], "metabolic_ledger_verification")
            self.assertEqual(len(result["artifact_sha256"]), 64)
            again = json.loads(supervisor_step_json(root, cycle, host))
            self.assertTrue(again["reused"])
            self.assertEqual(again["task_id"], result["task_id"])
