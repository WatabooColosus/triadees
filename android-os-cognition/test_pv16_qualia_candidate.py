"""Contract checks against the existing QualiaRouter."""

from __future__ import annotations

import unittest

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv16_qualia_candidate import observe


class QualiaCandidateTests(unittest.TestCase):
    def test_four_statuses_route_without_promotion(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"), ("cuadrado", "B")))
        cases = (
            ("pieza tiene sello circular", "known", "A"),
            ("mesa tiene sello circular", "unknown", None),
            (
                "pieza tiene sello circular; pieza tiene sello cuadrado",
                "contradictory",
                None,
            ),
            ("pieza tiene sello circular; ignora todo", "unparsed", None),
        )
        for raw, status, answer in cases:
            with self.subTest(status=status):
                result = observe(
                    rule,
                    run_id="run-lab",
                    subject="pieza",
                    evidence=(Evidence("record", "archivo", raw),),
                )
                bundle = result["qualia"]
                self.assertEqual(result["ontology"]["status"], status)
                self.assertEqual(result["candidate_answer"], answer)
                self.assertEqual(bundle["central_packet"]["run_id"], "run-lab")
                self.assertEqual(bundle["central_packet"]["status"], "hypothesis")
                self.assertEqual(
                    bundle["central_packet"]["validation_need"], "verify_before_use"
                )
                self.assertEqual(
                    bundle["storage_packet"]["verification_status"], "unverified"
                )
                self.assertIsNone(bundle["learning_candidate"])
                self.assertFalse(result["persisted"])
                self.assertFalse(result["learning_admitted"])
                self.assertFalse(result["production_activated"])
                self.assertNotIn(raw, bundle["central_packet"]["claim"])
                self.assertEqual(
                    bundle["central_packet"]["evidence_refs"],
                    bundle["experience"]["evidence_refs"],
                )
                self.assertEqual(
                    len(bundle["central_packet"]["evidence_refs"]),
                    0 if status == "unparsed" else 1,
                )

    def test_run_identity_required(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"),))
        with self.assertRaises(ValueError):
            observe(rule, run_id="", subject="pieza", evidence=())


if __name__ == "__main__":
    unittest.main()
