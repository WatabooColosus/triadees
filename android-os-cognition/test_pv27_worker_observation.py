"""Canonical queue observation, restricted claims and expired lease rejection."""

import tempfile
import unittest
from pathlib import Path

from worker_observation_lab import WorkerObservationLab

from triade.db import connection_metrics, sqlite3
from triade.runtime.event_scheduler import EventDrivenScheduler
from triade.runtime.task_leases import AutonomousTaskStore


class Host:
    permitted = True
    foreground = False

    def allowed(self):
        return self.permitted

    def foregroundPending(self):  # noqa: N802 - Android host contract
        return self.foreground


class WorkerObservationTests(unittest.TestCase):
    def test_bounded_pulse_and_live_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "worker-lab.sqlite3"
            baseline = connection_metrics()["open_connections"]
            store = AutonomousTaskStore(db)
            foreign = store.enqueue(
                "goal_lora_train",
                {},
                idempotency_key="outside-scope",
                priority=0,
            )
            pulse = store.enqueue(
                "pulse_check",
                {"scope": "synthetic_lab"},
                idempotency_key="pulse",
            )
            host = Host()
            resources = {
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
                db_path=db,
                host=host,
                read_resources=lambda: resources.copy(),
                worker_id="lab-worker",
            )
            host.foreground = True
            self.assertEqual(lab.tick()["status"], "deferred")
            self.assertEqual(store.get(pulse["task_id"])["attempt"], 0)
            host.foreground = False
            resources["ageMillis"] = 5001
            self.assertEqual(lab.tick()["status"], "deferred")
            resources["ageMillis"] = 0
            scheduler = EventDrivenScheduler(clock=lambda: 0.0)
            scheduler.add_job(
                "pulse", lab.tick, interval_seconds=30, run_immediately=True
            )
            result = scheduler.execute_due(max_jobs=1)[0]["result"]
            self.assertEqual(result["status"], "observed")
            self.assertFalse(result["full_worker_loop"])
            self.assertFalse(result["native_execution_authorized"])
            self.assertEqual(store.get(pulse["task_id"])["status"], "observed")
            self.assertEqual(store.get(foreign["task_id"])["status"], "pending")
            self.assertEqual(lab.tick()["status"], "idle")
            self.assertIsNone(store.claim("lab-worker", allowed_task_types=set()))
            expiring = store.enqueue(
                "pulse_check",
                {"scope": "synthetic_lab"},
                idempotency_key="expiry",
            )
            claimed = store.claim("old-worker", allowed_task_types={"pulse_check"})
            ident = (claimed["task_id"], "old-worker", claimed["lease_generation"])
            self.assertTrue(store.start(*ident))
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE autonomous_tasks SET lease_expires_at=? WHERE task_id=?",
                    ("2000-01-01T00:00:00+00:00", expiring["task_id"]),
                )
            self.assertFalse(store.mark_observed_live(*ident, "expired"))
            self.assertIn(expiring["task_id"], store.recover_expired())
            self.assertEqual(lab.tick()["status"], "observed")
            self.assertFalse(store.mark_observed_live(*ident, "old_generation"))
            self.assertEqual(store.get(foreign["task_id"])["attempt"], 0)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_WORKER_OBSERVATION_PASS scoped=true fenced=true full=false")
