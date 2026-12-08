"""Exercise real task leases and evidence, with synthetic resource readings."""

import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from metabolic_continuity import tick
from pv26_resident_maintenance import ResidentMaintenanceTurn
from resident_mission import execute

from triade.runtime.task_leases import AutonomousTaskStore


class Sensors:
    def metabolicSensors(self):
        return json.dumps({"ram_available_mb": 3072, "thermal": 0})


def resources():
    return {
        "ramMiB": 3072,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
        "ageMillis": 0,
    }


class ResidentMaintenanceTests(unittest.TestCase):
    def test_persistent_mission_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())
            self.assertEqual(cycle["status"], "PASS")
            allowed = False

            def create():
                return ResidentMaintenanceTurn(
                    root,
                    cycle["cycle_id"],
                    permitted=lambda: allowed,
                    foreground_pending=lambda: False,
                    read_resources=resources,
                )

            runner = create()
            self.assertEqual(runner.step()["reason"], "permit")
            self.assertFalse((root / "mission-artifacts").exists())
            allowed = True
            first = runner.step()
            self.assertTrue(first["mission_verified"], first)
            mission = first["mission"]
            self.assertFalse(mission["reused"])
            self.assertFalse(first["runner_connected"])
            self.assertEqual(runner.step()["status"], "IDLE")
            second = create().step()
            self.assertTrue(second["mission_verified"], second)
            self.assertTrue(second["mission"]["reused"])
            self.assertEqual(second["mission"]["task_id"], mission["task_id"])
            self.assertEqual(
                second["mission"]["artifact_sha256"], mission["artifact_sha256"]
            )
            store = AutonomousTaskStore(root / "metabolic.sqlite3")
            task = store.get(mission["task_id"])
            self.assertEqual(task["attempt"], 1)
            self.assertEqual(task["status"], "completed")
            Path(task["result_ref"]).unlink()
            missing = create().step()
            self.assertFalse(missing["mission_verified"])
            self.assertEqual(
                missing["mission"]["reason"], "completed_evidence_missing"
            )

    def test_callback_return_is_not_mission_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = ResidentMaintenanceTurn(
                tmp,
                999,
                permitted=lambda: True,
                foreground_pending=lambda: False,
                read_resources=resources,
            )
            result = runner.step()
            self.assertEqual(result["status"], "DISPATCHED")
            self.assertEqual(result["jobs"][0]["status"], "ok")
            self.assertFalse(result["mission_verified"])
            self.assertEqual(result["mission"]["reason"], "missing_metabolic_cycle")

    def test_revocation_at_handler_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())
            self.assertEqual(cycle["status"], "PASS")
            permits = iter((True, True, False))
            runner = ResidentMaintenanceTurn(
                root,
                cycle["cycle_id"],
                permitted=lambda: next(permits),
                foreground_pending=lambda: False,
                read_resources=resources,
            )
            result = runner.step()
            self.assertFalse(result["mission_verified"])
            self.assertEqual(result["mission"]["reason"], "admission_changed")
            self.assertFalse((root / "mission-artifacts").exists())


    def test_revocation_after_claim_does_not_consume_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())["cycle_id"]
            permits = iter((True, True, False))
            denied = execute(root, cycle, permit=lambda: next(permits))
            self.assertEqual(denied["reason"], "authorization_changed")
            store = AutonomousTaskStore(root / "metabolic.sqlite3")
            with closing(store._connect()) as con:
                row = con.execute(
                    "SELECT task_id,status,attempt FROM autonomous_tasks"
                ).fetchone()
            self.assertEqual(row["status"], "deferred")
            self.assertEqual(row["attempt"], 0)
            resumed = execute(root, cycle, permit=lambda: True)
            self.assertEqual(resumed["status"], "PASS", resumed)
            self.assertEqual(resumed["task_id"], row["task_id"])
            self.assertEqual(store.get(row["task_id"])["attempt"], 1)

    def test_revocation_before_publish_removes_partial_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())["cycle_id"]
            permits = iter((True, True, True, False))
            denied = execute(root, cycle, permit=lambda: next(permits))
            self.assertEqual(denied["reason"], "authorization_changed")
            store = AutonomousTaskStore(root / "metabolic.sqlite3")
            with closing(store._connect()) as con:
                row = con.execute(
                    "SELECT status,attempt,result_ref FROM autonomous_tasks"
                ).fetchone()
            self.assertEqual(row["status"], "cancelled")
            self.assertEqual(row["attempt"], 1)
            self.assertIsNone(row["result_ref"])
            self.assertEqual(list((root / "mission-artifacts").iterdir()), [])

    def test_expired_reservation_recovers_with_new_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())["cycle_id"]
            store = AutonomousTaskStore(root / "metabolic.sqlite3")
            with closing(store._connect()) as con:
                receipt = con.execute(
                    "SELECT r.receipt_id FROM metabolic_receipts r "
                    "JOIN metabolic_needs n ON n.need_id=r.need_id "
                    "WHERE r.cycle_id=? AND n.kind='health_check' "
                    "AND r.stage='verify' AND r.status='passed'",
                    (cycle,),
                ).fetchone()[0]
            task = store.enqueue(
                "pulse_check",
                {
                    "scope": "metabolic_ledger_verification",
                    "cycle_id": cycle,
                    "receipt_id": receipt,
                },
                idempotency_key="resident-verify:" + receipt,
                max_attempts=2,
            )
            ident = task["task_id"]
            old = store.claim_task(ident, "interrupted-worker", lease_seconds=30)
            generation = old["lease_generation"]
            self.assertTrue(store.start(ident, "interrupted-worker", generation))
            with closing(store._connect()) as con:
                con.execute(
                    "UPDATE autonomous_tasks SET lease_expires_at=? WHERE task_id=?",
                    ("2000-01-01T00:00:00+00:00", ident),
                )
            recovered = execute(root, cycle, permit=lambda: True)
            self.assertEqual(recovered["status"], "PASS", recovered)
            self.assertEqual(recovered["task_id"], ident)
            final = store.get(ident)
            self.assertEqual(final["attempt"], 2)
            self.assertGreater(final["lease_generation"], generation)
            self.assertFalse(
                store.complete(
                    ident, "interrupted-worker", generation, final["result_ref"]
                )
            )
            self.assertEqual(store.get(ident)["status"], "completed")
