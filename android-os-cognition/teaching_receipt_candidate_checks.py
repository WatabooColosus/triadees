"""Synthetic receipt validation; no native generation."""

import unittest

from teaching_receipt_candidate import digest, evaluate, protocol

MODEL_SHA = "a" * 64


def receipt():
    plan = protocol()
    rows = [
        {
            "trial_id": trial["trial_id"],
            "ok": True,
            "actual": (
                trial["expected"] if trial["condition"] == "lesson" else "DESCONOCIDO"
            ),
        }
        for trial in plan["trials"]
    ]
    return {
        "model_sha256": MODEL_SHA,
        "backend": "synthetic_fixture_not_native",
        "protocol_sha256": digest(plan),
        "rows": rows,
    }


class TeachingReceiptTests(unittest.TestCase):
    def test_complete_candidate_never_certifies_competence(self):
        data = receipt()
        result = evaluate(
            data, expected_digest=digest(data), expected_model_sha=MODEL_SHA
        )
        self.assertEqual(result["trials"], 48)
        self.assertEqual(result["decision"], "context_transfer_candidate")
        self.assertFalse(result["competence_certified"])
        self.assertFalse(result["production_activated"])

    def test_tampered_receipt(self):
        data = receipt()
        original = digest(data)
        data["rows"][0]["actual"] = "NORI"
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=original, expected_model_sha=MODEL_SHA)

    def test_missing_trial_even_with_new_digest(self):
        data = receipt()
        data["rows"].pop()
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=digest(data), expected_model_sha=MODEL_SHA)

    def test_control_failure(self):
        data = receipt()
        for row in data["rows"]:
            if row["trial_id"].endswith(":missing:lesson"):
                row["actual"] = "NORI"
        result = evaluate(
            data, expected_digest=digest(data), expected_model_sha=MODEL_SHA
        )
        self.assertEqual(result["decision"], "regressed")

    def test_model_identity_mismatch(self):
        data = receipt()
        with self.assertRaises(ValueError):
            evaluate(data, expected_digest=digest(data), expected_model_sha="b" * 64)
