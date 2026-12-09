"""Fixed transfer controls; synthetic answers are not native evidence."""

import unittest

from echo_evaluation import HELD_OUT
from pv31_transfer_evaluation import CASES, manifest, score


class TransferBenchmarkTest(unittest.TestCase):
    def test_fixed_references_and_balanced_labels(self):
        contract = manifest()
        self.assertEqual(contract, manifest())
        self.assertEqual(len(CASES), 12)
        self.assertEqual(sum(case[3] for case in CASES), 6)
        self.assertFalse(
            {case[0] for case in CASES} & {case[0] for case in HELD_OUT}
        )
        rows = [
            {"case_id": case[0], "answer": "SI" if case[3] else "NO"}
            for case in CASES
        ]
        result = score(rows, contract["manifest_sha256"])
        self.assertTrue(result["rubric_passed"])
        self.assertFalse(result["learning_demonstrated"])
        self.assertFalse(result["native_execution_attested"])
        self.assertFalse(result["promotion_allowed"])
        for row in rows:
            row["answer"] = "NO"
        result = score(rows, contract["manifest_sha256"])
        self.assertEqual(result["accuracy"], 0.5)
        self.assertFalse(result["rubric_passed"])
        rows[0]["answer"] = "No sé"
        self.assertEqual(score(rows, contract["manifest_sha256"])["unscorable"], 1)
        with self.assertRaises(ValueError):
            score(rows[:-1], contract["manifest_sha256"])
        with self.assertRaises(ValueError):
            score(rows[::-1], contract["manifest_sha256"])
        with self.assertRaises(ValueError):
            score(rows, "invalid")
        print("PV31_TRANSFER_BENCHMARK_PASS cases=12 balanced=true fixture=true")
