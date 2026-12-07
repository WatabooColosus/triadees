"""Synthetic end-to-end acceptance with explicit non-production boundaries."""

from __future__ import annotations

import unittest

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv17_integrated_cycle import run_shadow
from pv17_rest_policy import SECOND
from teaching_receipt_candidate import digest
from test_pv16_learning_ledger import fixture
from test_pv17_rest_policy import sample

from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.metabolism.contracts import MetabolicPolicy
from triade.metabolism.policy import PolicyEngine


def cycle(*, risk="low", hot=False, improved=False, anchor=None):
    receipt = fixture(improved=improved)
    ticks = (1, 6, 11, 16)
    samples = tuple((sample(tick), tick * SECOND) for tick in ticks)
    if hot:
        samples += ((sample(17, thermal=3), 17 * SECOND),)
    return run_shadow(
        InputPacket("Evaluar evidencia", run_id="pv17-lab"),
        SignalPacket("pv17-lab", "analyze", "calm", "medium", risk),
        MemoryPacket("pv17-lab", confidence=0.9),
        Rule("archivo", "sello", (("circular", "A"), ("cuadrado", "B"))),
        subject="pieza",
        evidence=(Evidence("source", "archivo", "pieza tiene sello circular"),),
        samples=samples,
        policy=PolicyEngine(
            MetabolicPolicy(enabled_kinds=frozenset({"learning_evaluation"}))
        ),
        receipt=receipt,
        expected_anchor=anchor if anchor is not None else digest(receipt),
    )


class IntegratedCycleTests(unittest.TestCase):
    def test_complete_shadow_cycle_preserves_boundary(self) -> None:
        for improved in (False, True):
            with self.subTest(improved=improved):
                result = cycle(improved=improved)
                self.assertEqual(result["status"], "shadow_complete")
                self.assertEqual(result["central"]["epistemic_status"], "known")
                self.assertEqual(
                    result["assessment"]["assessment"]["decision"],
                    "candidate_only" if improved else "not_admitted",
                )
                self.assertEqual(
                    len(result["formation"]["candidates"]), 0 if improved else 2
                )
                self.assertTrue(result["continuity"]["temporary_storage_verified"])
                self.assertFalse(result["continuity"]["stable_memory_written"])
                self.assertFalse(result["execution_authorized"])
                self.assertFalse(result["production_activated"])
                self.assertEqual(result["native_calls"], 0)
                anchor = result.pop("trace_sha256")
                self.assertEqual(digest(result), anchor)

    def test_thermal_and_safety_stop_before_storage(self) -> None:
        for result, status in (
            (cycle(hot=True), "deferred"),
            (cycle(risk="critical"), "safety_deferred"),
        ):
            self.assertEqual(result["status"], status)
            self.assertNotIn("ledger_anchor", result)
            self.assertNotIn("formation", result)
            self.assertFalse(result["execution_authorized"])

    def test_tampered_receipt_rejected(self) -> None:
        with self.assertRaises(ValueError):
            cycle(anchor="0" * 64)


if __name__ == "__main__":
    unittest.main()
