"""Tests del loop Living Workers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from triade.runtime import task_leases
from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers.contracts import WorkerRunConfig
from triade.workers.worker_loop import WorkerLoop


def test_worker_loop_once_runs_all_default_tasks(tmp_path: Path) -> None:
    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )

    result = loop.run(
        WorkerRunConfig(
            max_iterations=1,
            sleep_seconds=0,
            once=True,
            runs_dir=str(tmp_path / "runs"),
            lock_file=str(tmp_path / "lock"),
            stop_file=str(tmp_path / "stop"),
        )
    )

    assert result["status"] == "completed"
    assert result["tasks_completed"] >= 1
    assert result["autonomous_tasks_governed"] is True
    drain = result["last_drain"]
    assert drain["max_seconds"] == 2.0
    assert drain["max_tasks"] == 20
    assert drain["claimed"] >= 1
    assert drain["elapsed_seconds"] >= 0
    governed = AutonomousTaskStore(tmp_path / "triade.db").claim("verification-worker")
    assert governed is None
    assert (Path(result["artifact_dir"]) / "summary.json").exists()


def test_worker_loop_budget_preserves_pending_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the real queue and budget without model or handler latency."""
    db_path = tmp_path / "triade.db"
    store = AutonomousTaskStore(db_path)
    pulse = store.enqueue("pulse_check", {}, idempotency_key="pv22-pulse", priority=1)
    debt = store.enqueue(
        "system_debt_scan", {}, idempotency_key="pv22-debt", priority=90
    )
    executed = []

    def run_cycle() -> dict:
        loop = WorkerLoop(
            db_path=db_path,
            runs_dir=tmp_path / "runs",
            lock_file=tmp_path / "lock",
            stop_file=tmp_path / "stop",
        )
        monkeypatch.setattr(loop.scheduler, "schedule_cycle", lambda *_: [])
        monkeypatch.setattr(loop.backpressure, "allows", lambda *_, **__: True)

        def execute(leased, run_ref, artifact_dir, config, summary):
            task_id = str(leased["task_id"])
            generation = int(leased["lease_generation"])
            assert store.start(task_id, run_ref, generation)
            assert store.mark_dry_run(task_id, run_ref, generation, "pv22-test")
            executed.append(task_id)
            return {"status": "dry_run"}

        monkeypatch.setattr(loop, "_execute_autonomous_task", execute)
        return loop.run(
            WorkerRunConfig(
                once=True,
                max_iterations=1,
                sleep_seconds=0,
                dry_run=True,
                concurrency_enabled=False,
                max_tasks_per_drain=1,
                runs_dir=str(tmp_path / "runs"),
                lock_file=str(tmp_path / "lock"),
                stop_file=str(tmp_path / "stop"),
            )
        )

    first = run_cycle()
    assert first["last_drain"]["claimed"] == 1
    assert first["last_drain"]["task_budget_reached"] is True
    assert executed == [pulse["task_id"]]
    waiting = store.get(debt["task_id"])
    assert waiting is not None
    assert waiting["status"] == "pending"
    assert waiting["attempt"] == 0

    second = run_cycle()
    assert second["last_drain"]["claimed"] == 1
    assert executed == [pulse["task_id"], debt["task_id"]]
    finished = store.get(debt["task_id"])
    assert finished is not None
    assert finished["status"] == "dry_run"
    assert finished["attempt"] == 1
    assert store.claim("verification-worker") is None


def test_worker_loop_pressure_preserves_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resource deferrals must never exhaust a task's execution attempts."""
    clock = datetime.now(UTC)
    monkeypatch.setattr(task_leases, "_now", lambda: clock)
    db_path = tmp_path / "triade.db"
    store = AutonomousTaskStore(db_path)
    debt = store.enqueue(
        "system_debt_scan", {}, idempotency_key="pv223-pressure", max_attempts=3
    )
    task_id = str(debt["task_id"])
    executed = []

    def run_cycle(*, resources_available: bool) -> dict:
        loop = WorkerLoop(
            db_path=db_path,
            runs_dir=tmp_path / "runs",
            lock_file=tmp_path / "lock",
            stop_file=tmp_path / "stop",
        )
        monkeypatch.setattr(loop.scheduler, "schedule_cycle", lambda *_: [])
        monkeypatch.setattr(
            loop.backpressure, "allows", lambda *_, **__: resources_available
        )

        def execute(leased, run_ref, artifact_dir, config, summary):
            generation = int(leased["lease_generation"])
            assert leased["task_id"] == task_id
            assert store.start(task_id, run_ref, generation)
            assert store.mark_dry_run(task_id, run_ref, generation, "pv223-test")
            executed.append(task_id)
            return {"status": "dry_run"}

        monkeypatch.setattr(loop, "_execute_autonomous_task", execute)
        return loop.run(
            WorkerRunConfig(
                once=True,
                max_iterations=1,
                dry_run=True,
                concurrency_enabled=False,
                runs_dir=str(tmp_path / "runs"),
                lock_file=str(tmp_path / "lock"),
                stop_file=str(tmp_path / "stop"),
            )
        )

    for _ in range(4):
        result = run_cycle(resources_available=False)
        assert result["last_drain"]["resource_deferrals"] == 1
        waiting = store.get(task_id)
        assert waiting is not None
        assert waiting["status"] == "deferred"
        assert waiting["attempt"] == 0
        assert store.claim("too-early") is None
        assert not executed
        clock += timedelta(seconds=6)

    result = run_cycle(resources_available=True)
    assert result["last_drain"]["resource_deferrals"] == 0
    finished = store.get(task_id)
    assert finished is not None
    assert finished["status"] == "dry_run"
    assert finished["attempt"] == 1
    assert executed == [task_id]
    assert store.claim("verification-worker") is None


def test_expired_worker_lease_fences_interrupted_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulate an interrupted process with a deterministic lease clock."""
    clock = datetime.now(UTC)
    monkeypatch.setattr(task_leases, "_now", lambda: clock)
    db_path = tmp_path / "triade.db"
    store = AutonomousTaskStore(db_path)
    task = store.enqueue("pulse_check", {}, idempotency_key="pv223-interrupted")
    task_id = str(task["task_id"])
    old = store.claim("interrupted-worker", lease_seconds=1)
    assert old is not None
    old_generation = int(old["lease_generation"])
    assert store.start(task_id, "interrupted-worker", old_generation)

    clock += timedelta(seconds=2)
    reopened = AutonomousTaskStore(db_path)
    assert task_id in reopened.recover_expired()
    fresh = reopened.claim("replacement-worker")
    assert fresh is not None
    assert fresh["task_id"] == task_id
    generation = int(fresh["lease_generation"])
    assert generation > old_generation
    assert not store.mark_dry_run(
        task_id, "interrupted-worker", old_generation, "stale-owner"
    )
    assert reopened.start(task_id, "replacement-worker", generation)
    assert reopened.mark_dry_run(
        task_id, "replacement-worker", generation, "recovered"
    )
    finished = reopened.get(task_id)
    assert finished is not None
    assert finished["status"] == "dry_run"
    assert reopened.claim("verification-worker") is None
