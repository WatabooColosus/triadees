"""Exercise authenticated-chat adapter with synthetic host and transport."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pv29_chat_metabolism import ChatMetabolicTurn, MetabolicTrace
from pv29_metabolic_owner import MetabolicOwner



def resources():
    # Standalone fixture: importing adaptive-rest tests pulls in desktop Runner.
    return {
        "ramMiB": 4096,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
        "ageMillis": 0,
    }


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
    def test_pv54_repeated_close_cannot_reverse_denial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_chat_metabolism.open_owner", return_value=owner):
                    turn = ChatMetabolicTurn(host, host, interactive=True)
                    turn.generate("system", "prompt", 32)
                    host.permitted = False
                    self.assertFalse(turn.finish(True))
                    host.permitted = True
                    self.assertFalse(turn.finish(True))
                    self.assertFalse(turn.finish(False))
                    self.assertFalse(host.scope)
                    self.assertFalse(
                        owner.snapshot(host.now)["foreground_continuation_candidate"]
                    )
                    self.assertEqual(host.calls, 1)
            finally:
                owner.close()

    def test_pv54_no_model_close_respects_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runner-rest.json"
            host = Host(path)
            rejected = ChatMetabolicTurn(host, host)
            self.assertFalse(rejected.finish(False))
            self.assertFalse(rejected.finish(True))
            accepted = ChatMetabolicTurn(host, host)
            self.assertTrue(accepted.finish(True))
            self.assertTrue(accepted.finish(True))
            self.assertFalse(path.exists())
            self.assertEqual(host.calls, 0)

    def test_pv54_failed_durable_finish_remains_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_chat_metabolism.open_owner", return_value=owner):
                    turn = ChatMetabolicTurn(host, host, interactive=True)
                    turn.generate("system", "prompt", 32)
                    with (
                        patch.object(
                            owner, "finish", side_effect=OSError("ledger unavailable")
                        ),
                        self.assertRaises(OSError),
                    ):
                        turn.finish(True)
                    self.assertFalse(turn.finish(True))
                    self.assertFalse(host.scope)
            finally:
                owner.close()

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
                readings = [1400, 1300, 1200, 1150, 1024, 1400]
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
                    turn = ChatMetabolicTurn(host, host, interactive=True)
                    turn.generate("system", "prompt", 32)
                    turn.generate("system", "prompt", 64)
                    self.assertTrue(turn.finish(True))
                    self.assertEqual(host.calls, 2)
                    self.assertFalse(host.scope)
            finally:
                owner.close()

    def test_ten_foreground_turns_without_background_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_chat_metabolism.open_owner", return_value=owner):
                    for _ in range(10):
                        turn = ChatMetabolicTurn(host, host, interactive=True)
                        turn.generate("system", "prompt", 32)
                        turn.generate("system", "prompt", 64)
                        self.assertTrue(turn.finish(True))
                        self.assertFalse(owner.maintenance_allowed())
                        self.assertFalse(host.scope)
                    self.assertEqual(host.calls, 20)
                    self.assertTrue(
                        owner.snapshot(host.now)["foreground_continuation_candidate"]
                    )
                    failing = ChatMetabolicTurn(host, host, interactive=True)
                    failing.generate("system", "prompt", 32)
                    self.assertFalse(failing.finish(False))
                    blocked = ChatMetabolicTurn(host, host, interactive=True)
                    with self.assertRaisesRegex(RuntimeError, "metabolic_recovery"):
                        blocked.generate("system", "prompt", 32)
                    self.assertFalse(blocked.finish(False))
                    self.assertEqual(host.calls, 21)
            finally:
                owner.close()

    def test_foreground_continuation_revoked_by_pressure_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_chat_metabolism.open_owner", return_value=owner):
                    turn = ChatMetabolicTurn(host, host, interactive=True)
                    turn.generate("system", "prompt", 32)
                    self.assertTrue(turn.finish(True))
                    host.now += 1000
                    owner.observe(
                        host.now, {**resources(), "lowMemory": True}, permitted=True
                    )
                    next_turn = ChatMetabolicTurn(host, host, interactive=True)
                    with self.assertRaisesRegex(RuntimeError, "metabolic_recovery"):
                        next_turn.generate("system", "prompt", 32)
                    self.assertFalse(next_turn.finish(False))
                    self.assertEqual(host.calls, 1)
            finally:
                owner.close()
            reopened = MetabolicOwner(path, 0)
            try:
                self.assertFalse(
                    reopened.reserve(
                        1,
                        resources(),
                        permitted=True,
                        foreground_pending=False,
                        interactive=True,
                    )
                )
            finally:
                reopened.close()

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
