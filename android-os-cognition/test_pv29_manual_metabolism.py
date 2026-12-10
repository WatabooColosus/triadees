"""Exercise manual diagnostics admission using the existing synthetic host."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pv29_manual_metabolism import SemanticTurn, resident_step
from pv29_metabolic_owner import MetabolicOwner
from test_pv29_chat_metabolism import Host


class SemanticHost(Host):
    def nomicVector(self, role, text):
        self.calls += 1
        self.now += 1000
        return json.dumps({"status": "PASS"})


class ManualMetabolismTests(unittest.TestCase):
    def test_explicit_semantic_test_after_healthy_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = SemanticHost(path)
            owner = MetabolicOwner(path, 0)
            try:
                self.assertTrue(
                    owner.reserve(
                        0,
                        json.loads(host.readResources()),
                        permitted=True,
                        foreground_pending=False,
                        interactive=True,
                    )
                )
                host.now = 1000
                owner.finish(host.now, successful=True)
                self.assertFalse(owner.maintenance_allowed())
                with patch("pv29_manual_metabolism.open_owner", return_value=owner):
                    test = SemanticTurn(host, host, interactive=True)
                    test.nomicVector("query", "Hola")
                    self.assertTrue(test.finish(True))
                    self.assertFalse(owner.maintenance_allowed())
                    resident = SemanticTurn(host, host)
                    with self.assertRaisesRegex(RuntimeError, "metabolic_recovery"):
                        resident.nomicVector("query", "Hola")
                    self.assertFalse(resident.finish(False))
                    self.assertEqual(host.calls, 1)
            finally:
                owner.close()

    def test_semantic_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = SemanticHost(path)
            owner = MetabolicOwner(path, 0)
            try:
                with patch("pv29_manual_metabolism.open_owner", return_value=owner):
                    turn = SemanticTurn(host, host)
                    self.assertFalse(path.exists())
                    turn.nomicVector("query", "Hola")
                    self.assertFalse(owner.maintenance_allowed())
                    self.assertTrue(turn.finish(True))
                    self.assertFalse(turn.finish(True))
                    with self.assertRaisesRegex(RuntimeError, "semantic_budget"):
                        turn.nomicVector("query", "Hola")
                    self.assertEqual(host.calls, 1)
                    denied = SemanticTurn(host, host)
                    with self.assertRaisesRegex(RuntimeError, "metabolic_recovery"):
                        denied.nomicVector("query", "Hola")
                    self.assertFalse(denied.finish(False))
                    self.assertEqual(host.calls, 1)
                    self.assertFalse(owner.maintenance_allowed())
                    for now in (30000, 60000, 90000, 120000):
                        host.now = now
                        owner.observe(
                            now, json.loads(host.readResources()), permitted=True
                        )
                    self.assertTrue(owner.maintenance_allowed())
                    revoked = SemanticTurn(host, host)
                    revoked.nomicVector("query", "Hola")
                    host.permitted = False
                    with self.assertRaisesRegex(RuntimeError, "metabolic_authority"):
                        revoked.nomicVector("query", "Hola")
                    self.assertFalse(revoked.finish(False))
                    self.assertEqual(
                        owner.snapshot(host.now)["remaining_minimum_ms"], 60000
                    )
            finally:
                owner.close()
            print("PV29_MANUAL_METABOLISM_PASS semantic=true revoked=true fixture=true")

    def test_resident_embedding_accounts_for_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            host = SemanticHost(path)
            owner = MetabolicOwner(path, 0)
            try:

                def step(root, token, transport, permit):
                    self.assertIs(permit, host)
                    transport.nomicVector("document", "Hola")
                    return json.dumps({"status": "PASS", "added": 1})

                with (
                    patch("pv29_manual_metabolism.open_owner", return_value=owner),
                    patch("semantic_memory.resident_step_json", side_effect=step),
                ):
                    result = json.loads(resident_step(tmp, "fixture", host, host))
                    self.assertEqual(result["added"], 1)
                    self.assertEqual(host.calls, 1)
                    self.assertFalse(owner.maintenance_allowed())
                    self.assertEqual(
                        owner.snapshot(host.now)["remaining_minimum_ms"], 15000
                    )
            finally:
                owner.close()
            print("PV29_RESIDENT_SEMANTIC_PASS recovery=true fixture=true")
