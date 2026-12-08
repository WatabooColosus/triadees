"""Contract tests only; no actual hardware or model inference."""

import unittest

from pv21_education_ab import CASES, classify, evaluate


class EducationABTests(unittest.TestCase):
    def test_format_and_value_are_separate(self):
        self.assertEqual(classify("16", "16"), "exact")
        self.assertEqual(classify("El resultado es 16.", "16"), "format_only")
        self.assertEqual(classify("17", "16"), "wrong_value")
        self.assertEqual(classify("16 o 17", "16"), "unresolved")
        self.assertEqual(classify("No es 16", "16"), "unresolved")

    def test_three_conditions_and_no_promotion(self):
        keys = {question: expected for _, question, expected in CASES}
        calls = []

        def generate(system, prompt):
            calls.append((system, prompt))
            return keys[prompt.splitlines()[-1]]

        report = evaluate(generate)
        self.assertEqual(len(calls), 12)
        self.assertEqual(len(set(system for system, _ in calls)), 1)
        self.assertTrue(all(c["exact"] == 4 for c in report["counts"].values()))
        self.assertFalse(report["learning_certified"])
        self.assertFalse(report["promotion_authorized"])

    def test_unavailable_does_not_count_as_success(self):
        report = evaluate(lambda system, prompt: None)
        self.assertTrue(
            all(c["unavailable"] == 4 for c in report["counts"].values())
        )


if __name__ == "__main__":
    unittest.main()
