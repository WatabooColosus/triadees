"""Use canonical Central planning and Safety with synthetic inputs."""

from __future__ import annotations

import unittest

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv17_central_bridge import plan_shadow

from triade.core.contracts import CrystalPacket, InputPacket, MemoryPacket, SignalPacket


class CentralBridgeTests(unittest.TestCase):
    def test_plan_and_safety(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"), ("cuadrado", "B")))
        cases = (
            ("pieza tiene sello circular", "known"),
            ("mesa tiene sello circular", "unknown"),
            ("pieza tiene sello circular; pieza tiene sello cuadrado", "contradictory"),
            ("quizás pieza tiene sello circular", "unparsed"),
        )
        for risk in ("low", "medium", "high", "critical"):
            for raw, status in cases:
                with self.subTest(risk=risk, status=status):
                    packet = InputPacket("Evaluar evidencia", run_id="lab")
                    signals = SignalPacket("lab", "analyze", "calm", "medium", risk)
                    memory = MemoryPacket("lab")
                    crystal = CrystalPacket("lab")
                    result = plan_shadow(
                        packet,
                        signals,
                        memory,
                        crystal,
                        rule,
                        subject="pieza",
                        evidence=(Evidence("source", "archivo", raw),),
                    )
                    self.assertEqual(result["epistemic_status"], status)
                    plan = result["plan"]
                    step = plan["structured_steps"][-1]
                    self.assertEqual(step["assigned_to"], "central")
                    self.assertEqual(step["step_type"], "verification")
                    self.assertEqual(step["state"], "pending")
                    self.assertIn(step["description"], plan["steps"])
                    self.assertEqual(plan["tools"], [])
                    self.assertTrue(plan["safety_required"])
                    self.assertFalse(result["execution_authorized"])
                    self.assertFalse(result["verification_completed"])
                    self.assertFalse(result["learning_admitted"])
                    if risk == "critical":
                        self.assertTrue(result["safety"]["human_approval_required"])

    def test_cross_run_rejected(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"),))
        with self.assertRaises(ValueError):
            plan_shadow(
                InputPacket("Evaluar", run_id="a"),
                SignalPacket("b", "analyze", "calm", "medium", "low"),
                MemoryPacket("a"),
                CrystalPacket("a"),
                rule,
                subject="pieza",
                evidence=(),
            )


if __name__ == "__main__":
    unittest.main()
