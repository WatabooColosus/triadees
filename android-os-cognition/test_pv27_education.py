"""Verify the real mobile detector against a fixed, separate answer key."""

import unittest

from echo_evaluation import compare_echo_scores, evaluate_echo_detector
from mobile_cycle import is_response_echo

from triade.neurons.curriculum import operational_curriculum


class EchoEducationTests(unittest.TestCase):
    def test_independent_rubric_and_negative_controls(self):
        baseline = evaluate_echo_detector(is_response_echo)
        curriculum = operational_curriculum("response_echo")
        self.assertEqual(
            curriculum["held_out_case_ids"],
            [row["case_id"] for row in baseline["outcomes"]],
        )
        self.assertEqual(baseline["correct"], 8)
        self.assertEqual(baseline["accuracy"], 1.0)
        self.assertFalse(curriculum["learned"])

        def always_echo(question, answer):
            return True

        weak = evaluate_echo_detector(always_echo)
        self.assertEqual(weak["correct"], 4)
        degraded = compare_echo_scores(baseline, weak)
        self.assertEqual(degraded["regressions"], 4)
        self.assertFalse(degraded["rubric_passed"])
        repeat = compare_echo_scores(
            baseline, evaluate_echo_detector(is_response_echo)
        )
        self.assertTrue(repeat["rubric_passed"])
        self.assertEqual(repeat["delta"], 0.0)
        self.assertFalse(repeat["learning_demonstrated"])
        self.assertFalse(repeat["promotion_allowed"])
        print("PV27_ECHO_RUBRIC_PASS cases=8 negative_control=4 learned=false")
