"""Check candidate recovery without inflating memory or Crystal."""

from __future__ import annotations

import unittest

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv17_crystal_continuity import experiment

from triade.core.contracts import MemoryPacket, SignalPacket


class CrystalContinuityTests(unittest.TestCase):
    def test_all_outcomes_are_recoverable_without_promotion(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"), ("cuadrado", "B")))
        cases = (
            ("pieza tiene sello circular", "known"),
            ("mesa tiene sello circular", "unknown"),
            ("pieza tiene sello circular; pieza tiene sello cuadrado", "contradictory"),
            ("quizás pieza tiene sello circular", "unparsed"),
        )
        for confidence in (0.0, 0.9):
            for raw, status in cases:
                with self.subTest(confidence=confidence, status=status):
                    signals = SignalPacket("lab", "analyze", "calm", "medium", "low")
                    memory = MemoryPacket("lab", confidence=confidence)
                    before = memory.to_dict()
                    result = experiment(
                        signals,
                        memory,
                        rule,
                        subject="pieza",
                        evidence=(Evidence("source", "archivo", raw),),
                    )
                    self.assertEqual(result["status"], status)
                    self.assertTrue(result["temporary_storage_verified"])
                    self.assertEqual(result["crystal_before"], result["crystal_after"])
                    self.assertEqual(memory.to_dict(), before)
                    self.assertEqual(len(result["recovery_digest"]), 64)
                    self.assertFalse(result["stable_memory_written"])
                    self.assertFalse(result["production_activated"])

    def test_cross_run_memory_rejected(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"),))
        with self.assertRaises(ValueError):
            experiment(
                SignalPacket("a", "analyze", "calm", "medium", "low"),
                MemoryPacket("b"),
                rule,
                subject="pieza",
                evidence=(),
            )


if __name__ == "__main__":
    unittest.main()
