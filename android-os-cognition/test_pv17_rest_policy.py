"""Synthetic clock and telemetry scenarios, not physical Android measurements."""

from __future__ import annotations

import unittest

from pv17_rest_policy import SECOND, RestState, advise

from triade.metabolism.contracts import MetabolicNeed, MetabolicPolicy
from triade.metabolism.policy import PolicyEngine


def sample(tick: int, **overrides) -> dict:
    return {
        "clock": "android_elapsed_realtime_nanos",
        "scope": "android_app_process",
        "sampleStartedElapsedNanos": tick * SECOND - 1,
        "sampleFinishedElapsedNanos": tick * SECOND,
        "ramMiB": 2500,
        "diskGiB": 20,
        "thermal": 0,
        "lowMemory": False,
        "charging": True,
        "powerSave": False,
        "batteryPercent": 80,
        **overrides,
    }


class RestPolicyTests(unittest.TestCase):
    def check(self, reading, tick, previous=None, policy=None):
        return advise(
            reading,
            now_ns=tick * SECOND,
            previous=previous if previous is not None else RestState(),
            need=MetabolicNeed("lab", "learning_evaluation"),
            policy=policy
            or PolicyEngine(
                MetabolicPolicy(enabled_kinds=frozenset({"learning_evaluation"}))
            ),
            mode="full",
        )

    def test_recovery_requires_sustained_fresh_samples(self) -> None:
        state = RestState()
        for tick in (1, 6, 11, 16):
            state, result = self.check(sample(tick), tick, state)
            expected = "observe" if tick < 16 else "eligible_for_native_review"
            self.assertEqual(result["recommendation"], expected)
            self.assertFalse(result["execution_authorized"])
            self.assertFalse(result["model_started"])
        state, result = self.check(sample(17, thermal=3), 17, state)
        self.assertEqual(result["recommendation"], "rest")
        self.assertEqual(state.healthy_samples, 0)

    def test_pressure_and_missing_telemetry(self) -> None:
        cases = (
            ({"ramMiB": 900}, "rest"),
            ({"ramMiB": 1300}, "observe"),
            ({"thermal": 3}, "rest"),
            ({"thermal": None}, "rest"),
            ({"lowMemory": True}, "rest"),
            ({"diskGiB": 1}, "rest"),
            ({"charging": False, "batteryPercent": 14}, "rest"),
            ({"charging": False, "batteryPercent": 20}, "observe"),
            ({"powerSave": True}, "observe"),
        )
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                _, result = self.check(sample(1, **overrides), 1)
                self.assertEqual(result["recommendation"], expected)
                self.assertFalse(result["bodega_write_authorized"])

    def test_replay_stale_and_policy_denial(self) -> None:
        state, _ = self.check(sample(1), 1)
        for reading, tick in ((sample(1), 1), (sample(2), 10)):
            _, result = self.check(reading, tick, state)
            self.assertEqual(result["recommendation"], "rest")
        state = RestState()
        for tick in (1, 6, 11, 16):
            state, result = self.check(sample(tick), tick, state, PolicyEngine())
        self.assertEqual(result["recommendation"], "observe")
        self.assertIn("not_enabled", result["reason"])


if __name__ == "__main__":
    unittest.main()
