"""Exercise original packaged task leases across actual host process exits."""

import json
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from triade.db import sqlite3
from triade.runtime import task_leases

Store = task_leases.AutonomousTaskStore
WORKER = "f1-fixture-worker"


def claim(db, ident):
    store = Store(db)
    task = store.claim_task(ident, WORKER, lease_seconds=30)
    assert task is not None
    generation = task["lease_generation"]
    assert store.start(ident, WORKER, generation)
    return {"task_id": ident, "lease_generation": generation}


def child(db, ident, action):
    result = subprocess.check_output(
        [sys.executable, "-S", __file__, str(db), ident, action],
        text=True,
        timeout=30,
    )
    return json.loads(result)


def expire(db, ident):
    # Deterministic clock fixture. No sleeping, no production DB or clock change.
    with closing(sqlite3.connect(db)) as con, con:
        assert (
            con.execute(
                "UPDATE autonomous_tasks SET lease_expires_at=? WHERE task_id=?",
                ("2000-01-01T00:00:00+00:00", ident),
            ).rowcount
            == 1
        )


def run(package):
    expected = package / "triade/runtime/task_leases.py"
    assert Path(task_leases.__file__).resolve() == expected.resolve()
    with tempfile.TemporaryDirectory(prefix="f1-lease-") as folder:
        root = Path(folder)
        db = root / "synthetic.sqlite3"
        store = Store(db)
        payload = {"scope": "synthetic_f1_queue_recovery"}
        task = store.enqueue(
            "pulse_check", payload, idempotency_key="recover", max_attempts=2
        )
        ident = task["task_id"]
        first = child(db, ident, "claim")
        assert store.get(ident)["status"] == "running"
        assert store.claim_task(ident, "other") is None
        expire(db, ident)
        # The expired owner must lose authority even before recovery/reclaim.
        old = first["lease_generation"]
        artifact = root / "result.json"
        artifact.write_text(json.dumps({"task_id": ident}), encoding="utf-8")
        assert not store.renew(ident, WORKER, old)
        assert not store.start(ident, WORKER, old)
        assert not store.complete(ident, WORKER, old, str(artifact))
        assert not store.prepare_completion(ident, WORKER, old, str(artifact))
        assert not store.cancel(ident, WORKER, old, "expired")
        assert store.fail(ident, WORKER, old, "expired") == {"status": "not_owner"}
        assert store.get(ident)["status"] == "running"
        reopened = Store(db)
        assert reopened.recover_expired() == [ident]
        assert reopened.get(ident)["status"] == "recovered"
        second = child(db, ident, "claim")
        current = second["lease_generation"]
        assert current == old + 1
        assert not reopened.renew(ident, WORKER, old)
        assert not reopened.cancel(ident, WORKER, old, "stale")
        assert not reopened.complete(ident, WORKER, old, str(artifact))
        assert not reopened.complete(ident, WORKER, current, str(root / "missing.json"))
        assert reopened.complete(ident, WORKER, current, str(artifact))
        duplicate = reopened.enqueue(
            "pulse_check", payload, idempotency_key="recover", max_attempts=2
        )
        assert duplicate["task_id"] == ident
        persisted = child(db, ident, "read")
        assert persisted["status"] == "completed"
        assert persisted["result_ref"] == str(artifact)
        assert persisted["attempt"] == 2
        assert reopened.claim_task(ident, WORKER) is None
        cancelled = reopened.enqueue("pulse_check", payload, idempotency_key="cancel")[
            "task_id"
        ]
        active = child(db, cancelled, "claim")
        assert reopened.cancel(
            cancelled, WORKER, active["lease_generation"], "fixture_cancel"
        )
        assert child(db, cancelled, "read")["status"] == "cancelled"
        assert reopened.claim_task(cancelled, WORKER) is None
        exhausted = reopened.enqueue(
            "pulse_check", payload, idempotency_key="exhaust", max_attempts=1
        )["task_id"]
        leased = reopened.claim_task(exhausted, WORKER)
        assert leased is not None
        expire(db, exhausted)
        assert not reopened.defer_unstarted(
            exhausted, WORKER, leased["lease_generation"], "resources"
        )
        assert reopened.recover_expired() == [exhausted]
        assert child(db, exhausted, "read")["status"] == "dead_letter"
        assert reopened.claim_task(exhausted, WORKER) is None
        with closing(sqlite3.connect(db)) as con:
            assert con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            assert con.execute("PRAGMA foreign_key_check").fetchone() is None
        return {
            "status": "PASS",
            "scope": "packaged_canonical_lease_host_process_fixture",
            "real_process_reopen": True,
            "expiry_fixture": True,
            "expired_owner_rejected_before_recovery": True,
            "stale_generation_rejected_after_reclaim": True,
            "missing_artifact_rejected": True,
            "idempotent_enqueue": True,
            "cancelled": True,
            "exhausted_dead_letter": True,
            "full_worker_loop": False,
            "android_physical": False,
            "production": False,
        }


if __name__ == "__main__":
    if len(sys.argv) == 4:
        db, ident, action = sys.argv[1:]
        if action == "claim":
            print(json.dumps(claim(db, ident)))
        elif action == "read":
            print(json.dumps(Store(db).get(ident)))
        else:
            raise ValueError("unknown fixture operation")
    elif len(sys.argv) == 2:
        print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
    else:
        raise SystemExit("expected generated package path")
