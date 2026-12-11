"""F1.6.2b isolated receipt-to-task dispatch; no production entry point."""

import fcntl
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_central_inline_probe import PublicationFixture
from f1_metabolic_direction_probe import SensorFixture, select_need
from metabolic_continuity import tick

from triade.runtime.task_leases import AutonomousTaskStore


def dispatch(directory, cycle_id, host):
    """Persist a pending mission, without claiming, starting or executing it.

    The receipt identity is stable across Central planning runs. The first
    accepted plan identity is retained, not silently replaced on retries.
    The isolated queue is not connected to a background consumer.
    """
    base = {"status": "DEFERRED", "execution_authorized": False, "production": False}
    root = Path(directory).resolve()
    db = root / "metabolic.sqlite3"
    if not db.is_file():
        return {**base, "reason": "missing_cycle"}
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {**base, "reason": "ledger_busy"}
        proposed = select_need(root, cycle_id, host)
        if proposed["status"] != "PROPOSED":
            return {**base, "reason": proposed["reason"]}
        candidate = proposed["candidate"]
        payload = {
            "scope": "isolated_metabolic_mission",
            "cycle_id": candidate["cycle_id"],
            "receipt_id": candidate["receipt_id"],
            "central_run_id": candidate["central_run_id"],
        }
        # No task consumer is enabled. A pending row is NOT an execution grant.
        store = AutonomousTaskStore(root / "worker-probe-v1" / "queue.db")
        task = store.enqueue(
            "pulse_check",
            payload,
            idempotency_key=candidate["idempotency_key"],
            max_attempts=2,
        )
        persisted = task["payload"]
        if (
            task["task_type"] != "pulse_check"
            or set(persisted) != set(payload)
            or persisted["scope"] != payload["scope"]
            or persisted["cycle_id"] != cycle_id
            or persisted["receipt_id"] != candidate["receipt_id"]
            or not isinstance(persisted["central_run_id"], str)
            or not persisted["central_run_id"].startswith("run-")
            or task["payload_hash"] != store.payload_hash(persisted)
        ):
            return {**base, "reason": "idempotency_contract_conflict"}
        return {
            **base,
            "status": "QUEUED" if task["status"] == "pending" else "EXISTING",
            "task_id": task["task_id"],
            "task_status": task["status"],
            "central_run_id": persisted["central_run_id"],
            "receipt_id": persisted["receipt_id"],
        }


def run(package):
    import triade.runtime.task_leases as leases

    expected = package / "triade/runtime/task_leases.py"
    assert Path(leases.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-receipt-dispatch-") as directory:
        root = Path(directory)
        host = PublicationFixture()
        assert dispatch(root, 1, host)["reason"] == "missing_cycle"
        cycle = tick(root, SensorFixture())
        assert cycle["status"] == "PASS"
        ident = cycle["cycle_id"]
        db = root / "worker-probe-v1" / "queue.db"
        denied = dispatch(root, ident, PublicationFixture(allowed=False))
        assert denied["status"] == "DEFERRED" and not db.exists()
        with (root / "metabolic.lock").open("ab") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert dispatch(root, ident, host)["reason"] == "ledger_busy"
        first = dispatch(root, ident, host)
        assert first["status"] == "QUEUED" and not first["execution_authorized"]
        again = dispatch(root, ident, PublicationFixture())
        assert again == first
        store = AutonomousTaskStore(db)
        task = store.get(first["task_id"])
        assert task["attempt"] == 0 and task["lease_generation"] == 0
        assert task["payload"]["central_run_id"] == first["central_run_id"]
        assert task["payload"]["receipt_id"] == first["receipt_id"]
        with closing(sqlite3.connect(db)) as con:
            count = con.execute("SELECT count(*) FROM autonomous_tasks").fetchone()[0]
            assert count == 1
        later = tick(root, SensorFixture())
        assert later["status"] == "PASS"
        assert dispatch(root, ident, host)["reason"] == "superseded_cycle"
        second = dispatch(root, later["cycle_id"], host)
        assert second["task_id"] != first["task_id"]
        with closing(sqlite3.connect(db)) as con:
            count = con.execute("SELECT count(*) FROM autonomous_tasks").fetchone()[0]
            assert count == 2
            con.execute(
                "UPDATE autonomous_tasks SET payload_hash='tampered' WHERE task_id=?",
                (second["task_id"],),
            )
            con.commit()
        conflict = dispatch(root, later["cycle_id"], host)
        assert conflict["reason"] == "idempotency_contract_conflict"
        assert host.published == 0
        return {
            "status": "PASS",
            "scope": "isolated_verified_receipt_to_persistent_pending_mission",
            "canonical_queue": True,
            "duplicate_receipt_deduplicated": True,
            "first_central_identity_retained": True,
            "ledger_contention_deferred": True,
            "superseded_receipt_denied": True,
            "payload_conflict_denied": True,
            "execution_authorized": False,
            "execution_attempts": 0,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
