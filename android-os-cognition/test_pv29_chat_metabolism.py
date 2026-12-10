"""Exercise authenticated-chat adapter with synthetic host and transport."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pv29_chat_metabolism import ChatMetabolicTurn, MetabolicTrace
from pv29_metabolic_owner import MetabolicOwner
from test_pv29_adaptive_rest import resources


class Host:
    def __init__(self, path):
        self.path = path
        self.now = 0
        self.permitted = True
        self.scope = False
        self.calls = 0

    def metabolicPermit(self):
        return self.permitted

    def elapsedMillis(self):
        return self.now

    def restLedgerPath(self):
        return str(self.path)

    def readResources(self):
        return json.dumps(resources())

    def beginModelScope(self):
        if self.scope:
            raise RuntimeError("scope already held")
        self.scope = True

    def endModelScope(self):
        if not self.scope:
            raise RuntimeError("scope absent")
        self.scope = False

    def generate(self, system, prompt, limit):
        if not self.scope:
            raise RuntimeError("scope absent")
        self.calls += 1
        self.now += 1000
        return "{}"


class ChatMetabolismTests(unittest.TestCase):
    def test_endpoint_observation_is_not_peak(self):
        trace = MetabolicTrace("qwen")
        with tempfile.TemporaryDirectory() as tmp:
            host = Host(Path(tmp) / "runner-rest.json")
            with patch.object(
                host,
                "readResources",
                side_effect=[
                    json.dumps({**resources(), "ramMiB": 2640, "processPssMiB": 120}),
                    json.dumps({**resources(), "ramMiB": 2200, "processPssMiB": 550}),
                ],
            ):
                trace.sample(host)
                trace.sample(host)
        evidence = trace.evidence()
        self.assertEqual(evidence["observed_ram_drop_mib"], 440)
        self.assertEqual(evidence["maximum_observed_process_pss_mib"], 550)
        self.assertFalse(evidence["native_peak_measured"])

    def test_light_profile_consecutive_calls_under_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                readings = [2400, 1900, 1700, 1700, 1650, 2400]
                with (
                    patch("pv29_chat_metabolism.open_owner", return_value=owner),
                    patch.object(
                        host,
                        "readResources",
                        side_effect=[
                            json.dumps({**resources(), "ramMiB": ram})
                            for ram in readings
                        ],
                    ),
                ):
                    turn = ChatMetabolicTurn(host, host)
                    turn.generate("system", "prompt", 32)
                    turn.generate("system", "prompt", 64)
                    self.assertTrue(turn.finish(True))
                    self.assertEqual(host.calls, 2)
                    self.assertFalse(host.scope)
            finally:
                owner.close()

    def test_lazy_scope_recovery_and_revocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_chat_metabolism.open_owner", return_value=owner):
                    symbolic = ChatMetabolicTurn(host, host)
                    self.assertTrue(symbolic.finish(True))
                    self.assertFalse(path.exists())
                    first = ChatMetabolicTurn(host, host)
                    first.generate("system", "prompt", 32)
                    first.generate("system", "prompt", 64)
                    self.assertTrue(first.finish(True))
                    self.assertFalse(host.scope)
                    self.assertEqual(host.calls, 2)
                    waiting = ChatMetabolicTurn(host, host)
                    with self.assertRaisesRegex(RuntimeError, "metabolic_recovery"):
                        waiting.generate("system", "prompt", 32)
                    self.assertFalse(waiting.finish(False))
                    self.assertEqual(waiting.trace.failure_reason, "metabolic_recovery")
                    self.assertEqual(host.calls, 2)
                    for now in (30000, 60000, 90000, 120000):
                        host.now = now
                        owner.observe(now, resources(), permitted=True)
                    next_turn = ChatMetabolicTurn(host, host)
                    next_turn.generate("system", "prompt", 32)
                    host.permitted = False
                    with self.assertRaisesRegex(RuntimeError, "metabolic_authority"):
                        next_turn.generate("system", "prompt", 64)
                    self.assertFalse(next_turn.finish(False))
                    self.assertFalse(host.scope)
                    self.assertEqual(host.calls, 3)
                    self.assertEqual(
                        owner.snapshot(host.now)["remaining_minimum_ms"], 60000
                    )
            finally:
                owner.close()
            print("PV29_CHAT_METABOLISM_PASS lazy=true revoked=true fixture=true")
