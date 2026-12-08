"""Persistent pulse and atomic closure in the caller-driven supervisor."""

import tempfile
import unittest
from pathlib import Path

from worker_supervisor_lab import WorkerSupervisorLab

from triade.db import connection_metrics, sqlite3
from triade.runtime.task_leases import AutonomousTaskStore


class Host:
    foreground = False

    def allowed(self):
        return True

    def foregroundPending(self):
        return self.foreground


class WorkerSupervisorTests(unittest.TestCase):
    def test_pulse_resume_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "worker.sqlite3"
            baseline = connection_metrics()["open_connections"]
            store = AutonomousTaskStore(db)
            host = Host()
            now = [0.0]
            reading = {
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

            def supervisor(worker):
                return WorkerSupervisorLab(
                    db_path=db,
                    host=host,
                    read_resources=lambda: reading.copy(),
                    worker_id=worker,
                    clock=lambda: now[0],
                )

            first = supervisor("first")
            self.assertEqual(
                first.snapshot()["last_persisted_observation"]["status"], "not_started"
            )
            task = first.submit_pulse("a")
            self.assertEqual(first.poll()["status"], "observed")
            self.assertEqual(first.poll()["status"], "waiting")
            self.assertEqual(
                first.snapshot()["last_persisted_observation"]["cycle"], 1
            )
            self.assertEqual(first.submit_pulse("a")["task_id"], task["task_id"])
            host.foreground = True
            pending = first.submit_pulse("b")
            now[0] += 5
            self.assertEqual(first.poll()["status"], "deferred")
            self.assertEqual(store.get(pending["task_id"])["attempt"], 0)
            self.assertEqual(
                first.snapshot()["last_persisted_observation"]["cycle"], 1
            )
            first.stop()
            self.assertEqual(first.poll()["status"], "stopped")
            host.foreground = False
            second = supervisor("second")
            self.assertFalse(second.snapshot()["current_session_liveness_attested"])
            self.assertEqual(
                second.snapshot()["last_persisted_observation"]["cycle"], 1
            )
            self.assertEqual(second.poll()["status"], "observed")
            self.assertEqual(
                second.snapshot()["last_persisted_observation"]["cycle"], 2
            )
            second.stop()

            task = store.enqueue(
                "pulse_check", {"scope": "synthetic_lab"}, idempotency_key="rollback"
            )
            claimed = store.claim_task(task["task_id"], "rollback-worker")
            identity = (task["task_id"], "rollback-worker", claimed["lease_generation"])
            self.assertTrue(store.start_live(*identity))
            with sqlite3.connect(db) as conn:
                conn.execute(
                    """CREATE TRIGGER reject_heartbeat BEFORE UPDATE ON live_runtime_heartbeat
                    BEGIN SELECT RAISE(ABORT,'fixture rollback'); END"""
                )
            with self.assertRaises(sqlite3.IntegrityError):
                store.mark_observed_live(*identity, "fixture", heartbeat_ram_mib=4096)
            self.assertEqual(store.get(task["task_id"])["status"], "running")
            self.assertEqual(
                second.snapshot()["last_persisted_observation"]["cycle"], 2
            )
            with sqlite3.connect(db) as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM autonomous_task_transitions "
                    "WHERE task_id=? AND to_status='observed'",
                    (task["task_id"],),
                ).fetchone()[0]
                self.assertEqual(count, 0)
                conn.execute("DROP TRIGGER reject_heartbeat")
            self.assertTrue(
                store.mark_observed_live(*identity, "fixture", heartbeat_ram_mib=4096)
            )
            self.assertEqual(
                second.snapshot()["last_persisted_observation"]["cycle"], 3
            )
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_WORKER_SUPERVISOR_PASS restart=true rollback=true full=false")
