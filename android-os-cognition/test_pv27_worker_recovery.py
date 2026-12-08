"""Cooperative cancellation and bounded recovery for synthetic pulses."""

import tempfile
import unittest
from pathlib import Path

from worker_observation_lab import WorkerObservationLab

from triade.db import connection_metrics, sqlite3
from triade.runtime.cancellation import CancellationToken
from triade.runtime.task_leases import AutonomousTaskStore


class Host:
    def allowed(self):
        return True

    def foregroundPending(self):
        return False


class WorkerRecoveryTests(unittest.TestCase):
    def test_cancel_recover_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "worker.sqlite3"
            baseline = connection_metrics()["open_connections"]
            store = AutonomousTaskStore(db)
            foreign = store.enqueue(
                "pulse_check", {"scope": "other"}, idempotency_key="other", priority=0
            )
            claimed = store.claim_task(foreign["task_id"], "other-worker")
            self.assertIsNotNone(claimed)
            pulse = store.enqueue(
                "pulse_check", {"scope": "synthetic_lab"}, idempotency_key="lab"
            )
            token = CancellationToken()
            samples = 0

            def resources():
                nonlocal samples
                samples += 1
                if samples == 4:
                    token.cancel()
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

            lab = WorkerObservationLab(
                db_path=db, host=Host(), read_resources=resources, worker_id="lab"
            )
            cancelled = CancellationToken()
            cancelled.cancel()
            self.assertEqual(lab.tick(cancelled)["status"], "deferred")
            self.assertEqual(store.get(pulse["task_id"])["attempt"], 0)
            self.assertEqual(lab.tick(token)["status"], "discarded")
            task = store.get(pulse["task_id"])
            self.assertEqual(task["status"], "running")
            old = (task["task_id"], "lab", task["lease_generation"])
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE autonomous_tasks SET lease_expires_at=?",
                    ("2000-01-01T00:00:00+00:00",),
                )
            self.assertFalse(store.mark_observed_live(*old, "expired"))
            reopened = WorkerObservationLab(
                db_path=db, host=Host(), read_resources=resources, worker_id="new-lab"
            )
            self.assertEqual(reopened.tick()["status"], "recovered")
            self.assertEqual(store.get(foreign["task_id"])["status"], "leased")
            self.assertEqual(store.get(pulse["task_id"])["status"], "recovered")
            result = reopened.tick()
            self.assertEqual(result["status"], "observed")
            self.assertGreater(result["lease_generation"], old[2])
            self.assertFalse(store.mark_observed_live(*old, "stale"))
            self.assertEqual(reopened.tick()["status"], "idle")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            print("PV27_WORKER_RECOVERY_PASS cancelled=true scoped=true full=false")
