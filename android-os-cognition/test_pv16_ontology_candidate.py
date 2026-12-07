"""Synthetic structured-input tests; not evidence of LLM generalization."""

from __future__ import annotations

import unittest

from pv16_ontology_candidate import Fact, Rule, resolve

# Each domain has separately declared labels and eight test cases.
DOMAINS = (
    ("navigation", "beacon", "north", "south", "A17", "B39"),
    ("archive", "stamp", "circle", "square", "K21", "M47"),
    ("instrument", "signal", "pulse", "steady", "R28", "S59"),
)


class OntologyCandidateTests(unittest.TestCase):
    def test_frozen_cases(self) -> None:
        total = 0
        for domain, relation, a, b, label_a, label_b in DOMAINS:
            rule = Rule(domain, relation, ((a, label_a), (b, label_b)))
            fa = Fact("target", relation, a, "record-a")
            fb = Fact("target", relation, b, "record-b")
            cases = (
                ("known-a", (fa,), "known", label_a),
                ("known-b", (fb,), "known", label_b),
                ("missing-a", (), "unknown", None),
                (
                    "missing-b",
                    (Fact("target", relation, a, "source", True),),
                    "unknown",
                    None,
                ),
                ("conflict-a", (fa, fb), "contradictory", None),
                (
                    "conflict-b",
                    (fa, Fact("target", relation, a, "denial", True)),
                    "contradictory",
                    None,
                ),
                (
                    "unsupported-a",
                    (Fact("target", relation, "other", "source"),),
                    "unknown",
                    None,
                ),
                (
                    "unsupported-b",
                    (
                        Fact("other", relation, a, "source"),
                        Fact("target", "unrelated", b, "source"),
                    ),
                    "unknown",
                    None,
                ),
            )
            for case, facts, status, answer in cases:
                with self.subTest(domain=domain, case=case):
                    actual = resolve(rule, subject="target", facts=facts)
                    self.assertEqual(
                        (actual["status"], actual["answer"]), (status, answer)
                    )
                    self.assertFalse(actual["production_activated"])
                    self.assertFalse(actual["weights_changed"])
                    self.assertEqual(
                        actual,
                        resolve(rule, subject="target", facts=tuple(reversed(facts))),
                    )
                total += 1
        self.assertEqual(total, 24)

    def test_provenance_duplicates_and_untrusted_empty_source(self) -> None:
        rule = Rule("archive", "stamp", (("circle", "A"), ("square", "B")))
        fact = Fact("target", "stamp", "circle", "receipt-1")
        result = resolve(
            rule,
            subject="target",
            facts=(
                fact,
                fact,
                Fact("target", "stamp", "square", " "),
            ),
        )
        self.assertEqual(result["answer"], "A")
        self.assertEqual(result["sources"], ["receipt-1"])
        self.assertEqual(result["positive"], ["circle"])

    def test_ambiguous_rule_rejected(self) -> None:
        rule = Rule("archive", "stamp", (("circle", "A"), ("circle", "B")))
        with self.assertRaises(ValueError):
            resolve(rule, subject="target", facts=())


if __name__ == "__main__":
    unittest.main()
