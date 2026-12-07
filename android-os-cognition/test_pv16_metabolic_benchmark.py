"""Measurement contract tests using synthetic provider receipts."""

from __future__ import annotations

import unittest

from pv16_metabolic_benchmark import host_benchmark, inference_cost
from teaching_receipt_candidate import digest
from test_pv16_learning_ledger import fixture


class MetabolicBenchmarkTests(unittest.TestCase):
    def test_receipt_cost_and_unknown_telemetry(self) -> None:
        receipt = fixture(improved=True)
        result = inference_cost(receipt, expected_anchor=digest(receipt))
        for costs in result["costs"].values():
            self.assertEqual(costs["calls"], 24)
            self.assertEqual(costs["prompt_tokens"], 480)
            self.assertEqual(costs["output_tokens"], 24)
            self.assertEqual(costs["duration_ns"], 24000)
            self.assertEqual(costs["median_duration_ns"], 1000)
            self.assertIsNone(costs["cpu_seconds"])
            self.assertIsNone(costs["ram_mb"])
            self.assertIsNone(costs["thermal_status"])
        self.assertFalse(result["production_authorized"])

    def test_tampering_rejected(self) -> None:
        receipt = fixture(improved=False)
        anchor = digest(receipt)
        receipt["rows"][0]["duration_ns"] = 2
        with self.assertRaises(ValueError):
            inference_cost(receipt, expected_anchor=anchor)

    def test_host_measurements_are_bounded_and_not_android(self) -> None:
        report = host_benchmark()
        self.assertEqual(report["ontology"]["operations"], 2400)
        self.assertEqual(report["ledger_write"]["operations"], 24)
        self.assertEqual(report["ledger_read"]["operations"], 24)
        for name in ("ontology", "ledger_write", "ledger_read"):
            self.assertGreater(report[name]["wall_ns"], 0)
            self.assertGreater(report[name]["process_cpu_ns"], 0)
        self.assertGreater(report["database_bytes"], 0)
        self.assertGreater(report["process_lifetime_peak_rss_bytes"], 0)
        self.assertFalse(report["physical_android"])
        self.assertFalse(report["production_authorized"])
        self.assertEqual(report["model_calls"], 0)


if __name__ == "__main__":
    unittest.main()
