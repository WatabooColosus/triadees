"""Connect a real metabolic receipt to a bounded SQLite verification mission.

Isolated laboratory; the handler is not the full desktop WorkerLoop.
"""

import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from metabolic_continuity import tick

from triade.db import sqlite3
from triade.runtime.event_scheduler import EventDrivenScheduler
from triade.runtime.task_leases import AutonomousTaskStore
from triade.runtime.wake_bus import runtime_wake_event, wake_runtime


def run(cache, transport):
    with TemporaryDirectory(prefix="metabolic-queue-", dir=cache) as folder:
        root = Path(folder)
        cycle = tick(root, transport)
        assert cycle["status"] == "PASS", cycle
        db = root / "metabolic.sqlite3"
        with sqlite3.connect(db) as con:
            receipt = con.execute(
                "SELECT r.receipt_id FROM metabolic_receipts r "
                "JOIN metabolic_needs n ON n.need_id=r.need_id "
                "WHERE r.cycle_id=? AND n.kind='health_check' "
                "AND r.stage='verify' AND r.status='passed'",
                (cycle["cycle_id"],),
            ).fetchone()[0]
        store = AutonomousTaskStore(db)
        clock = [100.0]
        event = runtime_wake_event(db)
        scheduler = EventDrivenScheduler(clock=lambda: clock[0], wake_event=event)

        def enqueue():
            task = store.enqueue(
                "pulse_check",
                {
                    "scope": "isolated_sqlite_verification",
                    "cycle_id": cycle["cycle_id"],
                    "receipt_id": receipt,
                },
                idempotency_key="verify-metabolic:" + receipt,
                max_attempts=1,
            )
            wake_runtime(db)
            return task["task_id"]

        scheduler.add_job("metabolic-verification", enqueue, interval_seconds=20)
        assert scheduler.execute_due() == []
        clock[0] += 20
        jobs = scheduler.execute_due()
        assert len(jobs) == 1 and jobs[0]["status"] == "ok"
        ident = jobs[0]["result"]
        assert event.is_set() and enqueue() == ident
        owner = "android-lab-verifier"
        task = store.claim_task(ident, owner, lease_seconds=30)
        generation = task["lease_generation"]
        assert store.start(ident, owner, generation)
        # Actual SQLite operation, bounded by a progress handler.
        deadline = time.monotonic() + 2.0
        try:
            with sqlite3.connect(db, timeout=2) as con:
                con.set_progress_handler(
                    lambda: int(time.monotonic() >= deadline), 1000
                )
                integrity = con.execute("PRAGMA quick_check").fetchone()[0]
                fk_ok = con.execute("PRAGMA foreign_key_check").fetchone() is None
            if integrity != "ok" or not fk_ok:
                raise RuntimeError("SQLite verification failed")
            evidence = {
                "scope": "isolated_sqlite_verification",
                "task_id": ident,
                "cycle_id": cycle["cycle_id"],
                "receipt_id": receipt,
                "sqlite": integrity,
                "foreign_keys_ok": fk_ok,
            }
            artifact = root / "verification.json"
            with artifact.open("x", encoding="utf-8") as out:
                json.dump(evidence, out, sort_keys=True)
                out.flush()
                os.fsync(out.fileno())
            assert not store.complete(ident, owner, generation, str(root / "missing"))
            assert store.complete(ident, owner, generation, str(artifact))
        except Exception as exc:
            store.fail(ident, owner, generation, type(exc).__name__)
            raise
        persisted = AutonomousTaskStore(db).get(ident)
        assert persisted["status"] == "completed"
        assert persisted["result_ref"] == str(artifact)
        assert json.loads(artifact.read_text()) == evidence
        return json.dumps(
            {
                "status": "PASS",
                "scope": "metabolic_receipt_to_bounded_verification_task",
                "cycle_id": cycle["cycle_id"],
                "task_id": ident,
                "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                "duplicate_prevented": True,
                "completed_with_artifact": True,
                "full_worker_loop": False,
                "continuous_service": False,
            }
        )
