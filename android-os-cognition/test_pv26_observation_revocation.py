"""Revocation during staging must not publish a new observation."""

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import resident_life
import resident_qualia
from metabolic_continuity import tick
from resident_mission import execute
from test_pv26_resident_maintenance import Sensors, resources


class ObservationRevocationTests(unittest.TestCase):
    def fixture(self, root):
        cycle = tick(root, Sensors())
        self.assertEqual(cycle["status"], "PASS")
        mission = execute(root, cycle["cycle_id"])
        self.assertEqual(mission["status"], "PASS")
        return {**mission, "cycle_id": cycle["cycle_id"]}

    def test_qualia_revocation_during_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mission = self.fixture(root)
            allowed = True
            original = resident_qualia.observe

            def revoke(*args):
                nonlocal allowed
                result = original(*args)
                allowed = False
                return result

            with patch.object(resident_qualia, "observe", side_effect=revoke):
                result = resident_qualia.process(
                    root, mission, resources(), permit=lambda: allowed
                )
            self.assertEqual(result["status"], "PAUSED")
            target = resident_qualia.observation_path(
                root, mission["task_id"], mission["cycle_id"]
            )
            self.assertFalse(target.exists())
            self.assertFalse(list(target.parent.glob("staging-*")))
            allowed = True
            result = resident_qualia.process(
                root, mission, resources(), permit=lambda: allowed
            )
            self.assertEqual(result["status"], "PASS")
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            allowed = False
            result = resident_qualia.process(
                root, mission, resources(), permit=lambda: allowed
            )
            self.assertEqual(result["status"], "PAUSED")
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), digest)

    def test_life_revocation_during_staging_preserves_qualia(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mission = self.fixture(root)
            result = resident_qualia.process(root, mission, resources())
            self.assertEqual(result["status"], "PASS")
            source = resident_qualia.observation_path(
                root, mission["task_id"], mission["cycle_id"]
            )
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            allowed = True
            original = resident_life.MobileObservationPulse.tick

            def revoke(pulse):
                nonlocal allowed
                result = original(pulse)
                allowed = False
                return result

            with patch.object(resident_life.MobileObservationPulse, "tick", revoke):
                result = resident_life.process(
                    root, mission, resources(), permit=lambda: allowed
                )
            self.assertEqual(result["status"], "PAUSED")
            folder = root / "life-observations"
            self.assertFalse(list(folder.rglob("*.json")))
            self.assertFalse(list(folder.rglob("staging-*")))
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), digest)
            allowed = True
            result = resident_life.process(
                root, mission, resources(), permit=lambda: allowed
            )
            self.assertEqual(result["status"], "PASS")
            self.assertFalse(result["reused"])
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), digest)

    def test_publication_denial_is_not_overridden_by_cooperative_permit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mission = self.fixture(root)
            attempts = []

            def deny(staged, target):
                self.assertTrue(staged.is_file())
                self.assertFalse(target.exists())
                attempts.append(target)
                return False

            result = resident_qualia.process(
                root, mission, resources(), publish=deny
            )
            self.assertEqual(result["reason"], "publication_denied")
            self.assertEqual(len(attempts), 1)
            self.assertFalse(attempts[0].exists())
            self.assertFalse(list(attempts[0].parent.glob("staging-*")))

            def publish(staged, target):
                os.replace(staged, target)
                return True

            result = resident_qualia.process(
                root, mission, resources(), publish=publish
            )
            self.assertEqual(result["status"], "PASS")
            digest = hashlib.sha256(attempts[0].read_bytes()).hexdigest()
            result = resident_life.process(root, mission, resources(), publish=deny)
            self.assertEqual(result["reason"], "publication_denied")
            self.assertEqual(len(attempts), 2)
            self.assertFalse(attempts[1].exists())
            self.assertEqual(
                hashlib.sha256(attempts[0].read_bytes()).hexdigest(), digest
            )
            result = resident_life.process(
                root, mission, resources(), publish=publish
            )
            self.assertEqual(result["status"], "PASS")
