"""Exercise authenticated-chat adapter with synthetic host and transport."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pv29_chat_metabolism import ChatMetabolicTurn
from pv29_metabolic_owner import MetabolicOwner
from semantic_memory import MODEL_SHA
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

    def nomicVector(self, role, text):
        if self.scope:
            raise RuntimeError("Qwen scope still held")
        self.calls += 1
        self.now += 20000
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "vector": [1.0] + [0.0] * 767,
            }
        )

    def generate(self, system, prompt, limit):
        if not self.scope:
            raise RuntimeError("scope absent")
        self.calls += 1
        self.now += 1000
        return "{}"


class ChatMetabolismTests(unittest.TestCase):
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

    def test_composite_turn_and_reverse_order_denial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = Host(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_chat_metabolism.open_owner", return_value=owner):
                    turn = ChatMetabolicTurn(host, host)
                    turn.nomicVector("query", "Hola")
                    self.assertFalse(host.scope)
                    self.assertEqual(json.loads(path.read_text())["state"], "inflight")
                    self.assertFalse(owner.maintenance_allowed())
                    turn.generate("system", "prompt", 32)
                    turn.generate("system", "prompt", 64)
                    self.assertTrue(host.scope)
                    self.assertEqual(host.calls, 3)
                    self.assertTrue(turn.finish(True))
                    self.assertFalse(host.scope)
                    self.assertEqual(
                        owner.snapshot(host.now)["remaining_minimum_ms"], 22000
                    )
                    for now in (30000, 60000, 90000, 120000):
                        host.now = now
                        owner.observe(now, resources(), permitted=True)
                    next_turn = ChatMetabolicTurn(host, host)
                    next_turn.generate("system", "prompt", 32)
                    with self.assertRaisesRegex(RuntimeError, "semantic_sequence"):
                        next_turn.nomicVector("query", "Hola")
                    self.assertFalse(next_turn.finish(False))
                    self.assertFalse(next_turn.finish(True))
                    self.assertFalse(host.scope)
                    self.assertEqual(host.calls, 4)
            finally:
                owner.close()
            print("PV29_COMPOSITE_PASS sequential=true shared_rest=true fixture=true")
