"""Exercise the original Hypothalamus modulation method, not a mock."""

from __future__ import annotations

import unittest

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv17_hypothalamus_bridge import preview

from triade.core.contracts import SignalPacket
from triade.core.hypothalamus import Hypothalamus


class HypothalamusBridgeTests(unittest.TestCase):
    def test_epistemic_uncertainty_does_not_change_operational_state(self) -> None:
        # The modulation method is pure: no constructor, DB or model needed.
        hypothalamus = Hypothalamus.__new__(Hypothalamus)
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
                    signals = SignalPacket(
                        run_id="pv17-lab",
                        intent="analyze",
                        tone="calm",
                        urgency="medium",
                        risk=risk,
                        pv7={"humildad": 0.7, "paciencia": 0.8},
                        notes=["original"],
                    )
                    before = signals.to_dict()
                    result = preview(
                        hypothalamus,
                        signals,
                        rule,
                        subject="pieza",
                        evidence=(Evidence("source", "archivo", raw),),
                    )
                    self.assertEqual(signals.to_dict(), before)
                    self.assertEqual(result["epistemic_status"], status)
                    self.assertEqual(result["scope"], "shadow_only")
                    for key in before:
                        if key != "notes":
                            self.assertEqual(result["preview"][key], before[key])
                    self.assertIn("original", result["preview"]["notes"])
                    self.assertEqual(
                        result["central_packet"]["validation_need"], "verify_before_use"
                    )
                    self.assertFalse(result["learning_admitted"])
                    self.assertFalse(result["persisted"])
                    self.assertFalse(result["production_activated"])


if __name__ == "__main__":
    unittest.main()
