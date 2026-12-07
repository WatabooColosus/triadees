import json
import tempfile
import unittest
from pathlib import Path

from teaching_receipt_candidate import digest, evaluate, protocol
from teaching_receipt_candidate_checks import receipt
from teaching_report_verifier import MODEL_SHA, verify


class ReportChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "report.json"
        plan = protocol()
        data = receipt()
        data.update(model_sha256=MODEL_SHA, backend="llama.cpp-android-jni")
        for row in data["rows"]:
            row.update(tokens=2, prompt_tokens=30, duration_ns=1000, error=None)
        scope = {"profile": "synthetic-lab", "candidate": "native-context-transfer"}
        self.report = {
            "status": "MEASURED",
            "native_calls": 48,
            "protocol": plan,
            "receipt": data,
            "scope": scope,
            "lesson_anchor": digest(
                {
                    **scope,
                    "protocol_sha": digest(plan),
                    "lesson": plan["lesson"],
                    "irrelevant": plan["irrelevant"],
                }
            ),
            "receipt_anchor": digest({**scope, "receipt": data}),
            "evaluation": evaluate(
                data, expected_digest=digest(data), expected_model_sha=MODEL_SHA
            ),
            "production_activated": False,
        }

    def check(self, anchor=None):
        self.path.write_text(json.dumps(self.report))
        return verify(self.path, expected_report_digest=anchor or digest(self.report))

    def test_valid_synthetic_report(self):
        self.assertFalse(self.check()["native_provenance_certified"])

    def test_modified_external_anchor(self):
        anchor = digest(self.report)
        self.report["native_calls"] = 47
        with self.assertRaises(ValueError):
            self.check(anchor)

    def test_forged_score(self):
        self.report["evaluation"]["decision"] = "improved"
        with self.assertRaises(ValueError):
            self.check()

    def test_invalid_measurement(self):
        self.report["receipt"]["rows"][0]["tokens"] = 0
        self.report["receipt_anchor"] = digest(
            {**self.report["scope"], "receipt": self.report["receipt"]}
        )
        with self.assertRaises(ValueError):
            self.check()

    def test_foreign_scope(self):
        self.report["scope"]["profile"] = "foreign"
        with self.assertRaises(ValueError):
            self.check()
