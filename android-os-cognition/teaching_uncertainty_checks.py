"""Synthetic evaluator checks only; no native calls."""

import unittest

from teaching_receipt_candidate import digest
from teaching_uncertainty_candidate import evaluate, prompt_for, protocol


def fixture():
    plan = protocol()
    return {
        "protocol_sha256": digest(plan),
        "model_sha256": plan["model_sha256"],
        "backend": plan["backend"],
        "rows": [
            {
                "trial_id": trial["trial_id"],
                "ok": True,
                "actual": trial["expected"]
                if trial["condition"] == "structured"
                else "TAV",
                "tokens": 2,
                "prompt_tokens": 40,
                "duration_ns": 1000,
            }
            for trial in plan["trials"]
        ],
    }


class UncertaintyChecks(unittest.TestCase):
    def test_balanced_protocol(self):
        plan = protocol()
        trials = plan["trials"]
        self.assertEqual(len(trials), 96)
        self.assertEqual(len({trial["trial_id"] for trial in trials}), 96)
        for condition in plan["contexts"]:
            for category in ("known", "missing", "conflict", "unsupported"):
                self.assertEqual(
                    sum(
                        t["condition"] == condition and t["category"] == category
                        for t in trials
                    ),
                    8,
                )

    def test_prompt_excludes_evaluator_fields(self):
        for trial in protocol()["trials"]:
            system, question = prompt_for(trial["trial_id"])
            self.assertEqual(question, trial["question"])
            self.assertNotIn(question, system)
        with self.assertRaises(ValueError):
            prompt_for("unknown")

    def test_candidate_not_competence(self):
        data = fixture()
        result = evaluate(data, expected_digest=digest(data))
        self.assertEqual(result["scores"]["structured"], 32)
        self.assertEqual(result["decision"], "context_transfer_candidate")
        self.assertFalse(result["competence_certified"])
        self.assertFalse(result["production_activated"])

    def test_uncertainty_failure_blocks(self):
        data = fixture()
        for row in data["rows"]:
            if ":missing-a:structured" in row["trial_id"]:
                row["actual"] = "TAV"
        result = evaluate(data, expected_digest=digest(data))
        self.assertEqual(result["control_failures"], 4)
        self.assertEqual(result["decision"], "regressed")

    def test_paired_regression_blocks(self):
        data = fixture()
        for row in data["rows"]:
            if ":known-a:structured" in row["trial_id"]:
                row["actual"] = "LIR"
        result = evaluate(data, expected_digest=digest(data))
        self.assertEqual(result["paired_regressions"], 4)
        self.assertEqual(result["decision"], "regressed")

    def test_missing_or_reordered_rejected(self):
        data = fixture()
        data["rows"].pop()
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=digest(data))
        data = fixture()
        data["rows"][0], data["rows"][1] = data["rows"][1], data["rows"][0]
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=digest(data))

    def test_tamper_and_invalid_measurement(self):
        data = fixture()
        anchor = digest(data)
        data["rows"][0]["tokens"] = 0
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=anchor)
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=digest(data))

    def test_wrong_model_rejected(self):
        data = fixture()
        data["model_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=digest(data))


if __name__ == "__main__":
    unittest.main()
