"""Host tests of the actual Android governor adapter with synthetic readings."""

from __future__ import annotations

import unittest

from pv17_rest_policy import SECOND
from pv18_resident_gate import ResidentGate
from test_pv17_rest_policy import sample


class ResidentGateTests(unittest.TestCase):
    def test_recovery_and_immediate_thermal_stop(self) -> None:
        gate = ResidentGate()
        for tick in (1, 6, 11, 16):
            report = gate.review(sample(tick, cpuCount=8), native_now_ns=tick * SECOND)
            expected = "DEFERRED" if tick < 16 else "PREVIEW_ELIGIBLE"
            self.assertEqual(report["status"], expected)
            self.assertFalse(report["execution_authorized"])
            self.assertFalse(report["model_generation_allowed"])
        report = gate.review(sample(17, thermal=3), native_now_ns=17 * SECOND)
        self.assertEqual(report["status"], "DEFERRED")

    def test_missing_canonical_telemetry_cannot_be_overridden(self) -> None:
        gate = ResidentGate()
        for tick in (1, 6, 11, 16):
            report = gate.review(sample(tick), native_now_ns=tick * SECOND)
        self.assertEqual(report["status"], "DEFERRED")
        self.assertEqual(report["canonical"]["reason"], "telemetry_unavailable")
        report = gate.review(sample(17, cpuCount=8), native_now_ns=17 * SECOND)
        self.assertEqual(report["status"], "DEFERRED")

    def test_supervisor_cadence_and_gap_reset(self) -> None:
        gate = ResidentGate(supervisor_cadence=True)
        for tick in (1, 31, 61, 91):
            report = gate.review(sample(tick, cpuCount=8), native_now_ns=tick * SECOND)
            expected = "DEFERRED" if tick < 91 else "PREVIEW_ELIGIBLE"
            self.assertEqual(report["status"], expected)
        report = gate.review(sample(130, cpuCount=8), native_now_ns=130 * SECOND)
        self.assertEqual(report["status"], "DEFERRED")
        self.assertEqual(report["rest"]["healthy_samples"], 1)

    def test_replayed_sample_is_not_eligible(self) -> None:
        gate = ResidentGate()
        for tick in (1, 6, 11, 16):
            gate.review(sample(tick, cpuCount=8), native_now_ns=tick * SECOND)
        report = gate.review(sample(16, cpuCount=8), native_now_ns=16 * SECOND)
        self.assertEqual(report["status"], "DEFERRED")
        self.assertFalse(report["production_activated"])


if __name__ == "__main__":
    unittest.main()
