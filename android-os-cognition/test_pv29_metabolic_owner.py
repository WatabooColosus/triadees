"""Monotonic owner tests. No real weights, session or physical calibration."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pv29_metabolic_owner import (
    MetabolicOwner,
    _Registry,
    inspect_owner,
    semantic_admission,
)
from pv29_rest_ledger import RestLedger
from test_pv29_adaptive_rest import resources


class OwnerTests(unittest.TestCase):
    def test_manual_memory_budget_and_recovery(self):
        good = {**resources(), "ramMiB": 1200}
        self.assertTrue(MetabolicOwner.healthy(good))
        self.assertTrue(MetabolicOwner.healthy({**good, "ramMiB": 1024}))
        self.assertFalse(MetabolicOwner.healthy({**good, "ramMiB": 1023}))
        self.assertTrue(MetabolicOwner.healthy({**good, "ramMiB": 1024}, active=True))
        self.assertFalse(MetabolicOwner.healthy({**good, "ramMiB": 1023}, active=True))
        self.assertFalse(
            MetabolicOwner.healthy({**good, "ramMiB": 1024}, interactive=False)
        )
        self.assertFalse(
            MetabolicOwner.healthy({**good, "ramMiB": 1024, "lowMemory": True})
        )
        self.assertFalse(MetabolicOwner.healthy({**good, "ramMiB": 1024, "thermal": 1}))
        self.assertFalse(
            MetabolicOwner.healthy({**good, "ramMiB": 1024, "batteryPercent": 20})
        )
        self.assertFalse(MetabolicOwner.healthy({**good, "ramMiB": 1024, "diskGiB": 1}))
        self.assertFalse(
            MetabolicOwner.healthy({**good, "ramMiB": 1024, "ageMillis": 5001})
        )
        for override in (
            {"thermal": 1},
            {"lowMemory": True},
            {"powerSave": True},
            {"batteryPercent": 20},
            {"ageMillis": 5001},
            {"diskGiB": 1},
        ):
            self.assertFalse(MetabolicOwner.healthy({**good, **override}))
        with tempfile.TemporaryDirectory() as tmp:
            owner = MetabolicOwner(Path(tmp) / "runner-rest.json", 0)
            try:
                self.assertTrue(
                    owner.reserve(
                        0,
                        good,
                        permitted=True,
                        foreground_pending=False,
                        interactive=True,
                    )
                )
                owner.finish(1000, successful=True)
                for now in (6000, 11000, 16000, 21000):
                    owner.observe(now, good, permitted=True)
                self.assertTrue(owner.maintenance_allowed())
            finally:
                owner.close()

    def test_reservation_recovery_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            owner = MetabolicOwner(path, 0)
            try:

                def reserve(now, permitted=True):
                    return owner.reserve(
                        now, resources(), permitted=permitted, foreground_pending=False
                    )

                self.assertFalse(reserve(0, False))
                self.assertFalse(path.exists())
                self.assertTrue(owner.maintenance_allowed())
                self.assertTrue(reserve(1000))
                self.assertFalse(owner.maintenance_allowed())
                self.assertEqual(RestLedger.inspect(path)["state"], "inflight")
                self.assertFalse(reserve(2000))
                self.assertFalse(owner.snapshot(2000)["remaining_rest_known"])
                owner.finish(3000, successful=True)
                self.assertFalse(owner.maintenance_allowed())
                self.assertEqual(owner.snapshot(3000)["remaining_minimum_ms"], 15000)
                self.assertEqual(owner.snapshot(8000)["remaining_minimum_ms"], 10000)
                for now in (8000, 13000, 18000):
                    self.assertFalse(reserve(now))
                self.assertTrue(reserve(23000))
                owner.finish(24000, successful=False)
                self.assertEqual(owner.snapshot(24000)["remaining_minimum_ms"], 60000)
                self.assertFalse(owner.snapshot(24000)["execution_authorized"])
                with self.assertRaises(ValueError):
                    owner.snapshot(23000)
            finally:
                owner.close()
            reopened = MetabolicOwner(path, 0)
            try:
                self.assertEqual(reopened.snapshot(0)["remaining_minimum_ms"], 60000)
                self.assertFalse(reopened.snapshot(0)["execution_authorized"])
                self.assertFalse(reopened.maintenance_allowed())
                for now in (15000, 30000, 45000, 60000):
                    reopened.observe(now, resources(), permitted=True)
                self.assertTrue(reopened.maintenance_allowed())
                reopened.observe(65000, resources(), permitted=False)
            finally:
                reopened.close()
            print("PV29_OWNER_PASS monotonic=true persistent=true production=false")
            print("PV29_SEMANTIC_GATE_PASS recovery=true fixture=true")

    def test_supervisor_restores_existing_intent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "runner-rest.json"
            registry = _Registry()
            try:
                with patch("pv29_metabolic_owner._registry", registry):
                    self.assertIsNone(inspect_owner(path, 0, resources()))
                    self.assertFalse(path.exists())
                    ledger = RestLedger(path)
                    try:
                        ledger.begin()
                    finally:
                        ledger.close()
                    self.assertFalse(semantic_admission(path))
                    state = inspect_owner(path, 1000, resources())
                    self.assertEqual(state["remaining_minimum_ms"], 120000)
                    self.assertFalse(semantic_admission(path))
                    for now in (31000, 61000, 91000, 121000):
                        inspect_owner(path, now, resources())
                    self.assertTrue(semantic_admission(path))
            finally:
                if registry.owner is not None:
                    registry.owner.close()
            print("PV29_SUPERVISOR_RESTORE_PASS restart=true fixture=true")
