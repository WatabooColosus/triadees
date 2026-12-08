"""Deterministic transport fixtures, not real model inference."""

import hashlib
import json
import unittest

from pv21_knowledge_probe import CASE_IDS, evaluate

from triade.neurons.functional_evidence import CASES_BY_ID


def native(answer):
    return {
        "status": "ok",
        "provider": "llama.cpp-android-jni",
        "native_generation": True,
        "trace_integrity": "verified",
        "response": answer,
    }


class IndependentKnowledgeProbeTests(unittest.TestCase):
    def test_exact_questions_and_independent_key(self):
        questions = {CASES_BY_ID[i].question: CASES_BY_ID[i].expected for i in CASE_IDS}
        calls = []

        def run(question):
            calls.append(question)
            return native(questions[question])

        report = evaluate(run)
        self.assertEqual(calls, list(questions))
        self.assertEqual(report["counts"], {"pass": 9, "fail": 0, "unavailable": 0})
        self.assertEqual(report["coverage"], 1)
        self.assertEqual(report["accuracy_all_cases"], 1)
        self.assertFalse(report["hardware_execution_attested"])
        self.assertFalse(report["general_knowledge_certified"])
        self.assertFalse(report["promotion_authorized"])
        self.assertFalse(report["learning_certified"])
        expected = report.pop("sha256")
        self.assertEqual(
            expected,
            hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest(),
        )

    def test_echo_and_wrong_claims_do_not_pass(self):
        result = evaluate(lambda q: native(q))
        self.assertEqual(result["counts"]["fail"], 9)
        self.assertEqual(result["accuracy_all_cases"], 0)
        result = evaluate(lambda q: native("El cielo azul es una constelación."))
        self.assertEqual(result["counts"]["fail"], 9)

    def test_unavailable_and_fake_provenance_never_pass(self):
        for value in (
            None,
            {"status": "ok"},
            dict(native("4"), provider="policy"),
            dict(native("4"), trace_integrity="invalid"),
            dict(native("4"), native_generation=False),
        ):
            result = evaluate(lambda q, value=value: value)
            self.assertEqual(result["counts"]["unavailable"], 9)
            self.assertEqual(result["coverage"], 0)
            self.assertEqual(result["accuracy_all_cases"], 0)

    def test_exception_is_unavailable_not_false_success(self):
        def run(q):
            raise RuntimeError("fixture unavailable")

        report = evaluate(run)
        self.assertEqual(report["counts"]["unavailable"], 9)
        self.assertTrue(all(row["score"] is None for row in report["cases"]))
        self.assertTrue(all(row["reason"] == "RuntimeError" for row in report["cases"]))


if __name__ == "__main__":
    unittest.main()
