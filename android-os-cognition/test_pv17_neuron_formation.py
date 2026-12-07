"""Synthetic receipt checks; structural review is not demonstrated competence."""

from __future__ import annotations

import unittest

from pv17_neuron_formation import propose
from teaching_receipt_candidate import digest
from test_pv16_learning_ledger import fixture


class NeuronFormationTests(unittest.TestCase):
    def test_repeated_failures_propose_bounded_specs(self) -> None:
        receipt = fixture(improved=False)
        report = propose(receipt, expected_anchor=digest(receipt))
        self.assertEqual(
            {item["category"] for item in report["candidates"]}, {"known", "conflict"}
        )
        for item in report["candidates"]:
            self.assertEqual(item["affected_domains"], [0, 1, 2])
            self.assertIn("bypass_safety", item["spec"]["forbidden_actions"])
            self.assertEqual(item["spec"]["status"], "candidate_detected")
            self.assertEqual(
                item["structural_assessment"]["status"], "experimental_candidate"
            )
            self.assertFalse(item["behavior_certified"])
            self.assertFalse(item["central_authorized"])
        for key in (
            "registered",
            "activated",
            "learning_admitted",
            "production_activated",
        ):
            self.assertFalse(report[key])

    def test_no_candidate_when_compact_is_correct(self) -> None:
        receipt = fixture(improved=True)
        self.assertEqual(
            propose(receipt, expected_anchor=digest(receipt))["candidates"], []
        )

    def test_tampered_receipt_rejected(self) -> None:
        receipt = fixture(improved=False)
        anchor = digest(receipt)
        receipt["rows"][0]["actual"] = "altered"
        with self.assertRaises(ValueError):
            propose(receipt, expected_anchor=anchor)


if __name__ == "__main__":
    unittest.main()
