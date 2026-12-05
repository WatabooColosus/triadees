"""Isolated acceptance of the original queue and monotonic scheduler.

No user data, background service, desktop worker, shell or network is used.
"""

import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.runtime.event_scheduler import EventDrivenScheduler
from triade.runtime.task_leases import AutonomousTaskStore
from triade.runtime.wake_bus import runtime_wake_event, wake_runtime


def run(cache):
    with TemporaryDirectory(prefix="scheduler-probe-", dir=cache) as folder:
        root = Path(folder)
        db = root / "tasks.sqlite3"
        store = AutonomousTaskStore(db)
        clock = [100.0]
        wake = runtime_wake_event(db)
        scheduler = EventDrivenScheduler(clock=lambda: clock[0], wake_event=wake)

        def enqueue():
            task = store.enqueue(
                "pulse_check", {"scope": "synthetic"}, idempotency_key="probe-1"
            )
            wake_runtime(db)
            return task["task_id"]

        scheduler.add_job("pulse", enqueue, interval_seconds=20)
        assert scheduler.execute_due() == []
        clock[0] += 20
        result = scheduler.execute_due()
        assert len(result) == 1 and result[0]["status"] == "ok"
        ident = result[0]["result"]
        assert wake.is_set()
        assert enqueue() == ident
        assert scheduler.execute_due() == []
        first = store.claim("worker-a", lease_seconds=1)
        assert first["task_id"] == ident
        generation = first["lease_generation"]
        assert store.start(ident, "worker-a", generation)
        assert store.claim("worker-b") is None
        # A real lease expires; reopen the database to check durable recovery.
        time.sleep(1.2)
        recovered = AutonomousTaskStore(db)
        assert ident in recovered.recover_expired()
        second = recovered.claim("worker-b", lease_seconds=30)
        assert second["task_id"] == ident
        newer = second["lease_generation"]
        assert newer > generation
        assert recovered.start(ident, "worker-b", newer)
        artifact = root / "evidence.json"
        artifact.write_text(json.dumps({"scope": "synthetic"}), encoding="utf-8")
        assert not recovered.complete(ident, "worker-a", generation, str(artifact))
        assert not recovered.complete(ident, "worker-b", newer, str(root / "absent"))
        assert recovered.complete(ident, "worker-b", newer, str(artifact))
        assert AutonomousTaskStore(db).get(ident)["status"] == "completed"
        return json.dumps(
            {
                "status": "PASS",
                "scope": "original_scheduler_and_lease_store",
                "scheduled": 1,
                "duplicate_prevented": True,
                "lease_recovered": True,
                "stale_worker_rejected": True,
                "missing_artifact_rejected": True,
                "persisted_completion": True,
                "full_worker_loop": False,
            }
        )


if __name__ == "__main__":
    import sys

    print(run(sys.argv[1]))
