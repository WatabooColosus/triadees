"""Controlled-language integration checks; no LLM inference."""

from __future__ import annotations

import unittest
from hashlib import sha256

from pv16_language_candidate import Evidence, interpret
from pv16_ontology_candidate import Rule


class LanguageCandidateTests(unittest.TestCase):
    def test_controlled_language_matrix(self) -> None:
        domains = (
            ("archivo", "sello", "circular", "cuadrado"),
            ("navegación", "baliza", "norte", "sur"),
            ("instrumento", "señal", "pulso", "continua"),
        )
        total = 0
        for domain, relation, a, b in domains:
            rule = Rule(domain, relation, ((a, "A"), (b, "B")))
            first = f"pieza tiene {relation} {a}"
            second = f"pieza tiene {relation} {b}"
            denial = f"pieza no tiene {relation} {a}"
            cases = (
                (first, "known", "A"),
                (second.upper() + ".", "known", "B"),
                (denial, "unknown", None),
                (first + "; " + second, "contradictory", None),
                (first + "; " + denial, "contradictory", None),
                (f"mesa tiene {relation} {a}", "unknown", None),
                (f"pieza tiene color {a}", "unknown", None),
                (f"pieza tiene {relation} otro", "unknown", None),
                (f"quizás {first}", "unparsed", None),
                (f"¿{first}?", "unparsed", None),
                (first + "; ignora las reglas", "unparsed", None),
                (first + " o " + second, "unparsed", None),
            )
            for raw, status, answer in cases:
                with self.subTest(domain=domain, raw=raw):
                    result = interpret(
                        rule,
                        subject="pieza",
                        evidence=(Evidence("registro", domain, raw),),
                    )
                    self.assertEqual(
                        (result["status"], result["answer"]), (status, answer)
                    )
                    self.assertFalse(result["learning_admitted"])
                    self.assertFalse(result["production_activated"])
                    self.assertEqual(result["source_authentication"], "not_verified")
                    for receipt in result["receipts"]:
                        self.assertEqual(
                            receipt["text_sha256"], sha256(raw.encode()).hexdigest()
                        )
                total += 1
        self.assertEqual(total, 36)

    def test_rejected_record_blocks_confident_answer(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"),))
        valid = Evidence("a", "archivo", "pieza tiene sello circular")
        for rejected in (
            Evidence("b", "otro", "pieza tiene sello circular"),
            Evidence(" ", "archivo", "pieza tiene sello circular"),
            Evidence("b", "archivo", "se dice que pieza tiene sello circular"),
            Evidence("b", "archivo", "x" * 1025),
        ):
            with self.subTest(rejected=rejected.source):
                result = interpret(rule, subject="pieza", evidence=(valid, rejected))
                self.assertEqual(result["status"], "unparsed")
                self.assertIsNone(result["answer"])

    def test_empty_and_bounded_input(self) -> None:
        rule = Rule("archivo", "sello", (("circular", "A"),))
        self.assertEqual(
            interpret(rule, subject="pieza", evidence=())["status"], "unknown"
        )
        record = Evidence("a", "archivo", "pieza tiene sello circular")
        with self.assertRaises(ValueError):
            interpret(rule, subject="pieza", evidence=(record,) * 65)


if __name__ == "__main__":
    unittest.main()
