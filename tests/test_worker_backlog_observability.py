"""The queue observation must not claim or modify persisted tasks."""

from triade.runtime.task_leases import AutonomousTaskStore


def test_active_backlog_snapshot_is_read_only(tmp_path):
    store = AutonomousTaskStore(tmp_path / "queue.db")
    assert store.active_backlog_snapshot() == {
        "scope": "database_active_queue",
        "by_status": {},
        "waiting": 0,
        "in_flight": 0,
        "active": 0,
    }
    first = store.enqueue("pulse_check", {}, idempotency_key="first")
    second = store.enqueue("system_debt_scan", {}, idempotency_key="second")
    leased = store.claim_task(first["task_id"], "worker")
    assert leased is not None
    assert store.start(first["task_id"], "worker", leased["lease_generation"])
    before = store.get(second["task_id"])
    assert store.active_backlog_snapshot() == {
        "scope": "database_active_queue",
        "by_status": {"pending": 1, "running": 1},
        "waiting": 1,
        "in_flight": 1,
        "active": 2,
    }
    assert store.get(second["task_id"]) == before
    assert store.get(first["task_id"])["status"] == "running"
