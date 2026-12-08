"""Canonical Central/Safety admission against a real fixed maintenance mission."""

import tempfile
import unittest

from metabolic_continuity import tick
from pv26_central_maintenance import review_and_step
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
