"""Taxonomy fixture tests; no production data or model required."""

import hashlib
import unittest

from memory_taxonomy import classify


class TaxonomyTests(unittest.TestCase):
    def test_multiple_categories_and_exact_evidence(self):
        source = "🧠 Necesito corregir un ERROR del proyecto y su conexión."
        result = classify(source)
        self.assertEqual(result["status"], "CANDIDATES")
        self.assertEqual(
            result["source_sha256"],
            hashlib.sha256(source.encode("utf-8")).hexdigest(),
        )
        categories = {item["category"] for item in result["candidates"]}
        self.assertEqual(
            categories,
            {
                "goals.needs",
                "learning.errors",
                "projects.missions",
                "relations.connections",
            },
        )
        for item in result["candidates"]:
            for evidence in item["evidence"]:
                self.assertEqual(
                    source[evidence["start"] : evidence["end"]], evidence["text"]
                )
        self.assertFalse(result["verified_facts"])
        self.assertFalse(result["learning_promoted"])

    def test_no_substring_or_forced_category(self):
        self.assertEqual(classify("terror y proyección")["status"], "UNCLASSIFIED")
        self.assertEqual(classify("hola")["candidates"], [])

    def test_unicode_and_negation_do_not_assert_facts(self):
        result = classify("No tengo una MISIÓN. La definición no me gusta.")
        self.assertFalse(result["verified_facts"])
        self.assertIn(
            "projects.missions", {item["category"] for item in result["candidates"]}
        )

    def test_evidence_bounded_and_policy(self):
        result = classify("error " * 100)
        self.assertEqual(len(result["candidates"][0]["evidence"]), 8)
        for text in ("", " ", "x" * 65537, "abc<|def", "x\x00"):
            with self.assertRaises(ValueError):
                classify(text)
