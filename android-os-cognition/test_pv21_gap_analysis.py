"""Regression against the actual public Android CI measurement."""

import json
import unittest
from pathlib import Path

from pv21_gap_analysis import diagnose, report_digest

BASELINE = Path(__file__).resolve().parents[1] / "reports" / "PV21_NATIVE_BASELINE.json"


def load():
    return json.loads(BASELINE.read_text())["measurement"]["report"]


def reseal(report):
    report.pop("sha256")
    report["sha256"] = report_digest(report)
    return report


class GapAnalysisTests(unittest.TestCase):
    def test_real_baseline(self):
        result = diagnose(load())
        domains = {p["domain"]: p for p in result["proposals"]}
        self.assertEqual(len(domains["visual_text"]["cases"]["fail"]), 3)
        self.assertEqual(len(domains["python_text"]["cases"]["fail"]), 3)
        self.assertEqual(domains["android_cli_text"]["cases"]["fail"], ["adb4"])
        self.assertEqual(len(domains["android_cli_text"]["cases"]["pass"]), 2)
        self.assertFalse(result["learning_authorized"])
        self.assertFalse(result["neuron_creation_authorized"])
        self.assertTrue(
            all(not p["curriculum_authorized"] for p in result["proposals"])
        )

    def test_transport_numeric_types_preserve_original_digest(self):
        report = load()
        self.assertEqual(report_digest(report), report["sha256"])
        report["coverage"] = float(report["coverage"])
        for row in report["cases"]:
            row["score"] = float(row["score"])
        self.assertEqual(report_digest(report), report["sha256"])
        report["cases"][0]["score"] = False
        with self.assertRaises(ValueError):
            diagnose(report)

    def test_invalid_container_types(self):
        report = load()
        report["cases"] = {}
        with self.assertRaises(TypeError):
            diagnose(report)
        report = load()
        report["cases"][0] = None
        with self.assertRaises(TypeError):
            diagnose(report)

    def test_wrong_digest(self):
        report = load()
        report["counts"]["pass"] = 9
        with self.assertRaises(ValueError):
            diagnose(report)

    def test_resealed_inconsistency(self):
        report = load()
        report["counts"]["pass"] = 9
        with self.assertRaises(ValueError):
            diagnose(reseal(report))

    def test_resealed_wrong_case_domain(self):
        report = load()
        report["cases"][0]["domain"] = "android_cli_text"
        with self.assertRaises(ValueError):
            diagnose(reseal(report))

    def test_unavailable_is_not_knowledge_failure(self):
        report = load()
        report["cases"][0].update(status="unavailable", score=None)
        report["counts"]["fail"] -= 1
        report["counts"]["unavailable"] += 1
        report["coverage"] = 8 / 9
        result = diagnose(reseal(report))
        self.assertEqual(
            result["proposals"][0]["action"], "resolve_execution_before_assessment"
        )


if __name__ == "__main__":
    unittest.main()
