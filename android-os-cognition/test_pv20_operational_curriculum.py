"""Held-out fixtures exercise the existing runtime guard, not model learning."""

import hashlib
import json
import unittest

from mobile_cycle import is_response_echo

from triade.neurons.curriculum import operational_curriculum

CASES = (
    ("echo-1", "¿Dónde estás?", "DONDE ESTAS", True),
    ("echo-2", "Árbol, verde.", "arbol verde", True),
    ("echo-3", "Calcula 2 + 3", "Calcula 2 + 3.", True),
    ("echo-4", "a b c", "c b a", False),
    ("echo-5", "Qué es el sol", "Una estrella", False),
    ("echo-6", "Nombre de la ciudad", "Medellín", False),
    ("echo-7", "Define energía", "Define energía como capacidad", False),
    ("echo-8", "12", "13", False),
)


class OperationalCurriculumTests(unittest.TestCase):
    def test_runtime_guard_on_separate_cases(self):
        curriculum = operational_curriculum("response_echo")
        digest = curriculum.pop("sha256")
        self.assertEqual(
            digest,
            hashlib.sha256(
                json.dumps(curriculum, sort_keys=True, ensure_ascii=False).encode(
                    "utf-8"
                )
            ).hexdigest(),
        )
        self.assertEqual(curriculum["held_out_case_ids"], [case[0] for case in CASES])
        training = {(row["question"], row["answer"]) for row in curriculum["training"]}
        for case_id, question, answer, expected in CASES:
            with self.subTest(case=case_id):
                self.assertNotIn((question, answer), training)
                self.assertIs(is_response_echo(question, answer), expected)
        self.assertFalse(curriculum["learned"])
        self.assertFalse(curriculum["execution_authorized"])

    def test_unsupported_domains_do_not_invent_evaluators(self):
        for reason in ("stale_context_response", "verification_failed", "unknown"):
            self.assertEqual(
                operational_curriculum(reason)["status"], "evaluator_unavailable"
            )
