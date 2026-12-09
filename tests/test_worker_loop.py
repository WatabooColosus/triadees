"""Tests del loop Living Workers."""

from __future__ import annotations

import json
import pickle
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from threading import Barrier, Event
from types import SimpleNamespace

import pytest

from triade.core import orchestrator_coord, worker_autostart
from triade.core.contracts import SignalPacket
from triade.core.hypothalamus import Hypothalamus
from triade.core.neuron_missions import (
    NeuronEvidence,
    NeuronMission,
    NeuronMissionStore,
    NeuronWorkCycle,
)
from triade.core.orchestrator_coord import OrchestratorCoordinator
from triade.memory.hypothalamus_store import EmotionalState, mood_from_signals
from triade.models import ollama_client
from triade.models.hardware_profile import HardwareProfile
from triade.models.model_router import ModelRouter
from triade.runtime import backpressure, inference_authority, task_leases
from triade.runtime.inference_authority import foreground_inference, inference_turn
from triade.runtime.process_lock import (
    LockInspection,
    RuntimeProcessLock,
    inspect_worker_presence,
)
from triade.runtime.rest_observation import read_worker_rest
from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers.contracts import WorkerRunConfig
from triade.workers.mission_planner import MissionPlanner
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

    assert result["status"] == "completed", (
        result.get("errors"),
        result.get("last_drain"),
        loop.queue.list(limit=10),
    )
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
    assert reopened.mark_dry_run(task_id, "replacement-worker", generation, "recovered")
    finished = reopened.get(task_id)
    assert finished is not None
    assert finished["status"] == "dry_run"
    assert reopened.claim("verification-worker") is None


def test_coordination_expired_guard_cannot_release_successor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stale guard must not release a new turn in the same process."""
    clock = 1000.0
    monkeypatch.setattr(orchestrator_coord.time, "time", lambda: clock)
    db_path = tmp_path / "coordination.db"
    worker = OrchestratorCoordinator(db_path)
    supervisor = OrchestratorCoordinator(db_path)
    pulse = OrchestratorCoordinator(db_path)
    key = worker.LOCK_MISSIONS

    old_guard = worker.guard(key, "worker", ttl=2)
    new_guard = worker.guard(key, "worker", ttl=20)
    with old_guard as old_acquired:
        assert old_acquired
        assert not supervisor.can_execute_missions("supervisor")
        assert pulse.can_scan_memory_gaps("pulse")
        clock += 3
        assert new_guard.__enter__()
    try:
        assert not supervisor.can_execute_missions("supervisor")
        assert pulse.cleanup() == 0
    finally:
        new_guard.__exit__(None, None, None)
    assert supervisor.can_execute_missions("supervisor")
    supervisor.release(key, "supervisor")


def test_coordination_guard_releases_on_exception(tmp_path: Path) -> None:
    coordinator = OrchestratorCoordinator(tmp_path / "coordination.db")
    key = coordinator.LOCK_LEARNING
    with (
        pytest.raises(RuntimeError, match="interrupted"),
        coordinator.guard(key, "worker") as acquired,
    ):
        assert acquired
        raise RuntimeError("interrupted")
    with coordinator.guard(key, "supervisor") as acquired:
        assert acquired


def test_coordination_renewal_cannot_resurrect_expired_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = 1000.0
    monkeypatch.setattr(orchestrator_coord.time, "time", lambda: clock)
    lock = orchestrator_coord.CoordinationLock(tmp_path / "renewal.db")
    key = "exec:missions"
    assert lock.try_acquire(key, "worker-1", ttl_seconds=5)
    clock += 3
    assert not lock.renew(key, "supervisor", ttl_seconds=20)
    assert lock.renew(key, "worker-1", ttl_seconds=10)
    assert lock.renew(key, "worker-1", ttl_seconds=1)
    clock += 6
    assert not lock.try_acquire(key, "supervisor")
    clock += 4
    assert not lock.renew(key, "worker-1")
    assert lock.try_acquire(key, "supervisor", ttl_seconds=10)
    assert not lock.renew(key, "worker-1")
    lock.release(key, "worker-1")
    assert not lock.try_acquire(key, "pulse")
    lock.release(key, "supervisor")
    assert lock.try_acquire(key, "pulse")


@pytest.mark.parametrize("ttl", [0.0, -1.0, float("nan"), float("inf")])
def test_coordination_renewal_rejects_invalid_ttl(tmp_path: Path, ttl: float) -> None:
    lock = orchestrator_coord.CoordinationLock(tmp_path / "renewal.db")
    assert lock.try_acquire("exec:missions", "worker")
    with pytest.raises(ValueError, match="finite and positive"):
        lock.renew("exec:missions", "worker", ttl_seconds=ttl)


def test_worker_presence_does_not_recover_orphan_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "triade.db"
    store = AutonomousTaskStore(db_path)
    lock = tmp_path / "worker.lock"
    lock.write_text("old-lock", encoding="utf-8")
    monkeypatch.setattr(
        RuntimeProcessLock,
        "inspect",
        lambda _: LockInspection("stale", 1234, "process_missing"),
    )
    report = inspect_worker_presence(lock, db_path)
    assert report["classification"] == "orphan_candidate"
    assert report["live_leases"] == 0
    assert lock.read_text(encoding="utf-8") == "old-lock"

    task = store.enqueue("pulse_check", {}, idempotency_key="pv226-presence")
    assert store.claim("live-owner") is not None
    before = store.get(task["task_id"])
    report = inspect_worker_presence(lock, db_path)
    assert report["classification"] == "authority_present"
    assert report["live_leases"] == 1
    assert store.get(task["task_id"]) == before
    assert lock.exists()


def test_worker_presence_unreadable_identity_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "triade.db"
    AutonomousTaskStore(db_path)
    monkeypatch.setattr(
        RuntimeProcessLock,
        "inspect",
        lambda _: LockInspection("stale", 1234, "empty_cmdline"),
    )
    report = inspect_worker_presence(tmp_path / "lock", db_path)
    assert report["classification"] == "unknown"
    assert report["live_leases"] == 0
    missing = tmp_path / "missing.db"
    report = inspect_worker_presence(tmp_path / "lock", missing)
    assert report["classification"] == "unknown"
    assert report["live_leases"] is None
    assert not missing.exists()


def test_watchdog_respects_cooldown_and_operator_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_autostart, "_WORKER_THREAD", None)
    monkeypatch.setattr(worker_autostart, "_WORKER_STATE", {})
    monkeypatch.setattr(
        worker_autostart,
        "_decide_worker_mode",
        lambda _: ("cooldown", True, "resource_pressure"),
    )

    def unexpected_thread(**kwargs):
        pytest.fail("watchdog must not create a worker")

    monkeypatch.setattr(
        worker_autostart, "threading", SimpleNamespace(Thread=unexpected_thread)
    )
    state = worker_autostart.ensure_workers_alive({}, runs_dir=tmp_path)
    assert state["status"] == "blocked"
    assert not state["active"]

    monkeypatch.setattr(
        worker_autostart,
        "_decide_worker_mode",
        lambda _: ("full_local_guarded", False, None),
    )
    stop = tmp_path / ".triade_stop"
    stop.touch()
    state = worker_autostart.ensure_workers_alive({}, runs_dir=tmp_path)
    assert state["status"] == "stop_requested"
    assert stop.exists()

    stop.unlink()
    worker_autostart._WORKER_STATE["last_start_at"] = "previous"
    state = worker_autostart.ensure_workers_alive(
        {"workers_watchdog": False}, runs_dir=tmp_path
    )
    assert state["status"] == "inactive"


def test_watchdog_concurrent_restart_starts_one_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_autostart, "_WORKER_THREAD", None)
    monkeypatch.setattr(worker_autostart, "_WORKER_STATE", {})
    monkeypatch.setattr(
        worker_autostart,
        "_decide_worker_mode",
        lambda _: ("full_local_guarded", False, None),
    )
    monkeypatch.setattr(worker_autostart, "_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        worker_autostart,
        "build_workers_always_on_status",
        lambda **kwargs: dict(worker_autostart._WORKER_STATE),
    )
    barrier = Barrier(2, timeout=5)
    started = []

    class FakeWorkerThread:
        def __init__(self, **kwargs):
            self.alive = False
            barrier.wait()

        def start(self):
            self.alive = True
            started.append(self)

        def is_alive(self):
            return self.alive

    monkeypatch.setattr(
        worker_autostart, "threading", SimpleNamespace(Thread=FakeWorkerThread)
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(
            worker_autostart.ensure_workers_alive, {}, runs_dir=tmp_path
        )
        second = executor.submit(
            worker_autostart.ensure_workers_alive, {}, runs_dir=tmp_path
        )
        assert first.result(timeout=10)["active"]
        assert second.result(timeout=10)["active"]
    assert len(started) == 1


@pytest.mark.parametrize(
    ("free_mb", "expected_state", "allowed"),
    [
        (100, "critical", False),
        (1000, "observe_only", False),
        (5000, "observe_only", True),
    ],
)
def test_combined_disk_and_budget_pressure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    free_mb: int,
    expected_state: str,
    allowed: bool,
) -> None:
    ledger = SimpleNamespace(policy=lambda: {"mode": "observe_only"})
    monkeypatch.setattr(
        backpressure.shutil,
        "disk_usage",
        lambda _: SimpleNamespace(free=free_mb * 1024**2),
    )
    pressure = backpressure.RuntimeBackpressure(ledger, disk_path=tmp_path)
    snapshot = pressure.snapshot()
    assert snapshot.state == expected_state
    assert "daily_budget_exhausted" in snapshot.reasons
    assert pressure.allows("pulse_check", effectful=False)
    assert pressure.allows("neural_learning_distribution", effectful=True) is allowed


def test_legacy_dispatch_respects_resource_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )
    legacy_ids = []

    def schedule(*args):
        # Seed a historical row in this disposable database only. The
        # production migration continues to prohibit new legacy writes.
        with sqlite3.connect(loop.db_path) as conn:
            conn.execute(
                "UPDATE runtime_queue_compatibility SET legacy_writes_enabled=1 "
                "WHERE singleton=1"
            )
        try:
            task = loop.store.enqueue_task("system_debt_scan", {})
            legacy_ids.append(task.id)
        finally:
            with sqlite3.connect(loop.db_path) as conn:
                conn.execute(
                    "UPDATE runtime_queue_compatibility SET legacy_writes_enabled=0 "
                    "WHERE singleton=1"
                )
        return []

    def unexpected_dispatch(*args, **kwargs):
        pytest.fail("legacy dispatch bypassed resource admission")

    monkeypatch.setattr(loop.scheduler, "schedule_cycle", schedule)
    monkeypatch.setattr(loop.backpressure, "allows", lambda *_, **__: False)
    monkeypatch.setattr(loop, "_dispatch_autonomous_task", unexpected_dispatch)
    result = loop.run(
        WorkerRunConfig(
            once=True,
            max_iterations=1,
            concurrency_enabled=False,
            runs_dir=str(tmp_path / "runs"),
            lock_file=str(tmp_path / "lock"),
            stop_file=str(tmp_path / "stop"),
        )
    )
    assert result["status"] == "completed", result
    assert result["last_drain"]["resource_deferrals"] == 1
    legacy = loop.store.get_task(legacy_ids[0])
    assert legacy is not None
    rows = loop.queue.list(status="deferred")
    assert len(rows) == 1
    assert rows[0]["task_type"] == "system_debt_scan"
    assert rows[0]["attempt"] == 0
    assert rows[0]["payload"]["_legacy_task_id"] == legacy.id


@pytest.mark.parametrize(
    ("ram", "battery", "ac", "thermal", "state", "reason"),
    [
        (0.9, 90, True, "ok", "critical", "memory_critical"),
        (1.2, 90, True, "ok", "degraded", "memory_low"),
        (3.0, 10, False, "ok", "critical", "battery_critical"),
        (3.0, 20, False, "ok", "degraded", "battery_low"),
        (3.0, 90, True, "critical", "critical", "thermal_critical"),
        (3.0, 90, True, "high", "degraded", "thermal_high"),
    ],
)
def test_physical_pressure_admission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ram: float,
    battery: int,
    ac: bool,
    thermal: str,
    state: str,
    reason: str,
) -> None:
    sample = {
        "memory": {"available_gb": ram, "total_gb": 8},
        "power": {"battery_percent": battery, "ac_connected": ac},
        "thermal": {"thermal_status": thermal},
    }
    ledger = SimpleNamespace(policy=lambda: {"mode": "normal"})
    monkeypatch.setattr(
        backpressure.shutil,
        "disk_usage",
        lambda _: SimpleNamespace(free=5000 * 1024**2),
    )
    pressure = backpressure.RuntimeBackpressure(
        ledger, disk_path=tmp_path, physical_probe=lambda: sample
    )
    assert not pressure.allows("goal_lora_train", effectful=True)
    assert pressure.last_snapshot is not None
    assert pressure.last_snapshot.state == state
    assert reason in pressure.last_snapshot.reasons
    assert pressure.allows("pulse_check", effectful=False)
    sample["memory"]["available_gb"] = 3.0
    sample["power"]["ac_connected"] = True
    sample["thermal"]["thermal_status"] = "ok"
    assert pressure.allows("goal_lora_train", effectful=True)


def test_physical_pressure_unknown_memory_not_reported_as_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = SimpleNamespace(policy=lambda: {"mode": "normal"})
    monkeypatch.setattr(
        backpressure.shutil,
        "disk_usage",
        lambda _: SimpleNamespace(free=5000 * 1024**2),
    )
    pressure = backpressure.RuntimeBackpressure(
        ledger,
        disk_path=tmp_path,
        physical_probe=lambda: {"memory": {"total_gb": 0, "available_gb": 0}},
    )
    assert pressure.snapshot().memory_available_mb is None


def test_worker_shared_probe_survives_serialization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A process-local hardware adapter must not leak into spawn state."""
    from triade.core import resource_probe

    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )
    loop.runs_dir.mkdir()
    monkeypatch.setattr(
        resource_probe,
        "build_resource_probe",
        lambda: {
            "memory": {"available_gb": 0.75, "total_gb": 8},
            "power": {},
            "thermal": {},
        },
    )
    assert loop.backpressure.use_shared_physical_probe
    assert loop.backpressure.physical_probe is None
    restored = pickle.loads(pickle.dumps(loop))
    assert restored.backpressure.use_shared_physical_probe
    assert not restored.backpressure.allows("goal_lora_train", effectful=True)
    assert restored.backpressure.last_snapshot is not None
    assert "memory_critical" in restored.backpressure.last_snapshot.reasons


def test_adaptive_rest_requires_two_healthy_samples() -> None:
    rest = backpressure.AdaptiveRest(20)
    critical = backpressure.PressureSnapshot("critical", (), 500, 5000, None)
    normal = backpressure.PressureSnapshot("normal", (), 3000, 5000, None)
    rest.observe(critical, 100)
    assert rest.interval_seconds == 60
    assert rest.remaining(120) == 40
    assert not rest.report(120)["event_dispatch_allowed"]
    rest.observe(normal, 160)
    assert rest.state == "recovering"
    assert rest.interval_seconds == 30
    assert not rest.report(160)["event_dispatch_allowed"]
    rest.observe(critical, 190)
    assert rest.healthy_samples == 0
    rest.observe(normal, 250)
    assert rest.state == "recovering"
    rest.observe(normal, 280)
    assert rest.state == "normal"
    assert rest.interval_seconds == 20
    assert rest.report(280)["event_dispatch_allowed"]
    assert rest.remaining(280) == 0


def test_daemon_adaptive_rest_persists_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )
    monkeypatch.setattr(loop.scheduler, "schedule_cycle", lambda *_: [])
    monkeypatch.setattr(
        loop.backpressure,
        "snapshot",
        lambda: backpressure.PressureSnapshot(
            "critical", ("memory_critical",), 500, 5000, None
        ),
    )
    result = loop.run(
        WorkerRunConfig(
            once=False,
            daemon=True,
            max_iterations=1,
            sleep_seconds=20,
            concurrency_enabled=False,
            runs_dir=str(tmp_path / "runs"),
            lock_file=str(tmp_path / "lock"),
            stop_file=str(tmp_path / "stop"),
        )
    )
    assert result["status"] == "completed", result
    assert result["adaptive_rest"]["state"] == "critical"
    assert result["adaptive_rest"]["interval_seconds"] == 60
    assert result["live_scheduler"]["jobs"]["heartbeat"]["run_count"] >= 1
    report = loop.store.get_state("worker_rest")
    assert report is not None
    assert report["run_ref"] == result["run_ref"]
    assert not report["event_dispatch_allowed"]


def test_rest_observation_countdown_is_run_scoped(tmp_path: Path) -> None:
    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )
    assert read_worker_rest(loop.db_path)["status"] == "unavailable"
    loop.store.create_worker_run("rest-test", WorkerRunConfig(), loop.runs_dir)
    loop.store.set_state(
        "worker_rest",
        {
            "run_ref": "rest-test",
            "state": "critical",
            "observed_at_epoch": 100.0,
            "interval_seconds": 60.0,
            "remaining_seconds": 60.0,
            "event_dispatch_allowed": False,
            "pressure_reasons": ["memory_critical"],
        },
    )
    first = read_worker_rest(loop.db_path, now=120.0)
    assert first["remaining_seconds"] == 40.0
    assert first["status"] == "observed"
    assert not first["model_sleep_verified"]
    due = read_worker_rest(loop.db_path, now=160.0)
    assert due["status"] == "review_due"
    assert not due["event_dispatch_allowed"]
    assert read_worker_rest(loop.db_path, now=171.0)["status"] == "stale"
    assert read_worker_rest(loop.db_path, now=99.0)["status"] == "stale"
    loop.store.finish_worker_run("rest-test", "completed", {})
    stopped = read_worker_rest(loop.db_path, now=120.0)
    assert stopped["status"] == "inactive"
    assert stopped["remaining_seconds"] is None


def test_hypothalamus_rest_observation_preserves_signal(tmp_path: Path) -> None:
    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )
    hypothalamus = Hypothalamus(db_path=str(loop.db_path))
    signals = SignalPacket(
        run_id="foreground",
        intent="conversation",
        tone="constructive",
        urgency="medium",
        risk="low",
        pv7={"paciencia": 0.8},
    )
    original = signals.to_dict()
    previous = EmotionalState(fatigue=0.35)
    expected = mood_from_signals(signals, previous)
    loop.store.create_worker_run("rest-test", WorkerRunConfig(), loop.runs_dir)
    loop.store.set_state(
        "worker_rest",
        {
            "run_ref": "rest-test",
            "state": "critical",
            "observed_at_epoch": time.time(),
            "interval_seconds": 60.0,
            "remaining_seconds": 60.0,
            "event_dispatch_allowed": False,
        },
    )
    assert hypothalamus.operational_rest()["state"] == "critical"
    hypothalamus._annotate_operational_rest(signals)
    assert "descanso de despacho worker (critical)" in signals.notes[-1]
    updated = signals.to_dict()
    updated["notes"] = original["notes"]
    assert updated == original
    actual = mood_from_signals(signals, previous)
    assert actual.fatigue == expected.fatigue
    assert actual.primary_emotion == expected.primary_emotion
    assert actual.pv7_baseline == expected.pv7_baseline
    loop.store.finish_worker_run("rest-test", "completed", {})
    count = len(signals.notes)
    hypothalamus._annotate_operational_rest(signals)
    assert len(signals.notes) == count


@pytest.mark.parametrize(
    ("enabled", "status", "state", "low_resource", "base_url", "expected"),
    [
        (True, "observed", "critical", False, "http://localhost:11434", 0),
        (True, "review_due", "recovering", False, "http://localhost:11434", 0),
        (True, "stale", "critical", False, "http://localhost:11434", None),
        (True, "observed", "normal", False, "http://localhost:11434", None),
        (False, "observed", "critical", False, "http://localhost:11434", None),
        (False, "unavailable", "normal", True, "http://localhost:11434", 0),
        (True, "observed", "critical", False, "http://example.test", None),
    ],
)
def test_ollama_adaptive_residency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,
    status: str,
    state: str,
    low_resource: bool,
    base_url: str,
    expected: int | None,
) -> None:
    from triade.runtime import rest_observation

    monkeypatch.setenv("TRIADE_ADAPTIVE_MODEL_RESIDENCY", str(int(enabled)))
    monkeypatch.setenv("TRIADE_LOW_RESOURCE_MODE", str(int(low_resource)))
    monkeypatch.setattr(
        rest_observation,
        "read_worker_rest",
        lambda _: {"status": status, "state": state},
    )
    requests = []

    def fake_urlopen(request, *, timeout):
        requests.append((request.full_url, json.loads(request.data)))
        return BytesIO(b'{"response":"ok","model":"local","embeddings":[[0.1,0.2]]}')

    monkeypatch.setattr(ollama_client.urllib.request, "urlopen", fake_urlopen)
    client = ollama_client.OllamaClient(base_url=base_url, db_path=tmp_path / "db")
    assert client.generate("local", "hello").ok
    assert client.embed("local", "hello").ok
    assert [url for url, _ in requests] == [
        f"{base_url}/api/generate",
        f"{base_url}/api/embed",
    ]
    for _, payload in requests:
        assert payload.get("keep_alive") == expected
        assert ("keep_alive" in payload) is (expected is not None)


@pytest.mark.parametrize(
    ("models", "status", "count", "size"),
    [
        ([], "observed", 0, 0),
        (
            [{"name": "qwen", "size": 1000, "size_vram": 400}],
            "observed",
            1,
            1000,
        ),
        ([{"name": "qwen", "size": 1000}], "unavailable", None, None),
        (
            [{"name": "qwen", "size": 1000, "size_vram": 2000}],
            "unavailable",
            None,
            None,
        ),
    ],
)
def test_ollama_residency_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    models: list,
    status: str,
    count: int | None,
    size: int | None,
) -> None:
    requests = []

    def fake_urlopen(request, *, timeout):
        requests.append((request.get_method(), request.full_url, request.data))
        return BytesIO(json.dumps({"models": models}).encode())

    monkeypatch.setattr(ollama_client.urllib.request, "urlopen", fake_urlopen)
    client = ollama_client.OllamaClient(db_path=tmp_path / "db")
    report = client.residency_snapshot()
    assert report["status"] == status
    assert report["loaded_count"] == count
    assert report["reported_size_bytes"] == size
    assert not report["ram_released_verified"]
    assert not report["active_inference_verified"]
    assert requests == [("GET", "http://127.0.0.1:11434/api/ps", None)]


def test_ollama_residency_unreachable_is_not_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(*args, **kwargs):
        raise TimeoutError("provider unavailable")

    monkeypatch.setattr(ollama_client.urllib.request, "urlopen", unavailable)
    report = ollama_client.OllamaClient().residency_snapshot()
    assert report["status"] == "unavailable"
    assert report["loaded_count"] is None
    remote = ollama_client.OllamaClient(
        base_url="http://example.test"
    ).residency_snapshot()
    assert remote["status"] == "unsupported_remote"
    assert remote["loaded_models"] is None


@pytest.mark.parametrize(
    ("ram", "expected"),
    [(2.6, "qwen2.5:1.5b"), (1.4, "unavailable:no-shared-cognitive-model")],
)
def test_shared_cognitive_router(
    monkeypatch: pytest.MonkeyPatch, ram: float, expected: str
) -> None:
    monkeypatch.setenv("TRIADE_SHARED_COGNITIVE_MODEL", "1")
    monkeypatch.setenv("TRIADE_LOW_RESOURCE_MODEL", "qwen2.5:1.5b")
    router = ModelRouter(
        available_models=[
            "qwen2.5:1.5b",
            "qwen2.5:3b-instruct",
            "nomic-embed-text:latest",
        ],
        hardware=HardwareProfile(8, 8, ram, "low", []),
        provider="ollama",
    )
    for role in ("central", "hipotálamo", "creadora", "formadora", "educadora"):
        assert router.route(role).selected_model == expected
    assert router.route("central", prefer_depth=True).selected_model == expected
    assert router.route("embedding").selected_model == "nomic-embed-text:latest"


def test_shared_cognitive_router_excludes_specialized_models(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TRIADE_SHARED_COGNITIVE_MODEL", "1")
    monkeypatch.setenv("TRIADE_LOW_RESOURCE_MODEL", "nomic-embed-text:latest")
    monkeypatch.setenv("TRIADE_MEASURED_ROUTING_PATH", str(tmp_path / "missing.json"))
    router = ModelRouter(
        available_models=["nomic-embed-text:latest", "qwen2.5-coder:1.5b-base"],
        provider="ollama",
    )
    assert router.route("educator").selected_model == (
        "unavailable:no-shared-cognitive-model"
    )
    assert router.route("coder").selected_model == "qwen2.5-coder:1.5b-base"
    monkeypatch.setenv("TRIADE_SHARED_COGNITIVE_MODEL", "0")
    router = ModelRouter(
        available_models=["qwen2.5:1.5b", "qwen2.5:3b-instruct"],
        provider="ollama",
    )
    assert router.route("creator").selected_model == "qwen2.5:3b-instruct"


def test_serial_inference_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIADE_SERIAL_INFERENCE", "1")
    monkeypatch.setenv("TRIADE_ADAPTIVE_MODEL_RESIDENCY", "0")
    requests = []

    def fake_urlopen(request, *, timeout):
        requests.append(request.full_url)
        return BytesIO(b'{"response":"ok","model":"local","embeddings":[[0.1]]}')

    monkeypatch.setattr(ollama_client.urllib.request, "urlopen", fake_urlopen)
    db = tmp_path / "triade.db"
    first = ollama_client.OllamaClient(db_path=db)
    second = ollama_client.OllamaClient(db_path=db)
    with inference_turn(db) as acquired:
        assert acquired
        blocked = second.generate("local", "hello")
        assert not blocked.ok
        assert blocked.error == "inference_turn_unavailable"
        assert not second.embed("local", "hello").ok
        assert not requests
    assert first.generate("local", "hello").ok
    assert second.embed("local", "hello").ok
    assert len(requests) == 2
    assert not db.exists()


def test_inference_turn_released_on_exception(tmp_path: Path) -> None:
    db = tmp_path / "triade.db"
    with (
        pytest.raises(RuntimeError, match="interrupted"),
        inference_turn(db) as acquired,
    ):
        assert acquired
        raise RuntimeError("interrupted")
    with inference_turn(db) as acquired:
        assert acquired


def test_foreground_inference_waits_without_preemption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import contextmanager

    db = tmp_path / "triade.db"
    reserved = Event()
    original = inference_authority._writer_turn

    @contextmanager
    def observe_gate(path, timeout):
        with original(path, timeout) as acquired:
            if (
                acquired
                and timeout > 0
                and path.name.endswith(".inference-admission.sqlite3")
            ):
                reserved.set()
            yield acquired

    monkeypatch.setattr(inference_authority, "_writer_turn", observe_gate)

    def interactive():
        with foreground_inference(), inference_turn(db) as acquired:
            return acquired

    with ThreadPoolExecutor(max_workers=1) as pool:
        with inference_turn(db) as acquired:
            assert acquired
            future = pool.submit(interactive)
            assert reserved.wait(1.0)
            assert not future.done()
            with inference_turn(db) as background:
                assert not background
        assert future.result(timeout=3.0)
    with inference_turn(db) as acquired:
        assert acquired


def test_mission_planner_individual_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRIADE_NEURAL_MISSION_BUDGET", "1")
    db = tmp_path / "triade.db"
    store = NeuronMissionStore(db)
    past = (datetime.now(UTC) - timedelta(hours=2)).isoformat()

    def seed(neuron_id: int, *, actions: list[str] | None = None) -> int:
        mission_id = store.create_mission(
            NeuronMission(
                neuron_id=neuron_id,
                title=f"Mission {neuron_id}",
                mission="Inspect local evidence",
                status="experimental",
                allowed_actions=(
                    actions if actions is not None else ["observe", "diagnose"]
                ),
            )
        )
        store.record_evidence(
            NeuronEvidence(mission_id=mission_id, neuron_id=neuron_id, source="run")
        )
        return mission_id

    busy = seed(1)
    slow = seed(2)
    eligible = seed(3)
    seed(3)
    seed(4, actions=["observe"])
    served = seed(5)
    for _ in range(12):
        store.record_cycle(
            NeuronWorkCycle(mission_id=busy, neuron_id=1, created_at=past)
        )
    store.record_cycle(
        NeuronWorkCycle(
            mission_id=slow, neuron_id=2, duration_ms=120_000, created_at=past
        )
    )
    store.record_cycle(NeuronWorkCycle(mission_id=served, neuron_id=5, created_at=past))
    tasks = MissionPlanner(db)._plan_active_missions()
    assert [task.payload["mission_id"] for task in tasks] == [eligible, served]
    assert all(
        task.payload["mission_budget_policy"] == "observed_24h_v1" for task in tasks
    )
    monkeypatch.setenv("TRIADE_NEURAL_MISSION_BUDGET", "0")
    assert len(MissionPlanner(db)._plan_active_missions()) == 6


def test_experimental_neuronal_turn_is_explicit_and_governed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loop = WorkerLoop(
        db_path=tmp_path / "triade.db",
        runs_dir=tmp_path / "runs",
        lock_file=tmp_path / "lock",
        stop_file=tmp_path / "stop",
    )
    monkeypatch.setattr(loop.scheduler, "schedule_cycle", lambda *_: [])
    calls = []

    def turn():
        calls.append("tick")
        return {"status": "observed"}

    config = WorkerRunConfig(
        once=True,
        max_iterations=1,
        concurrency_enabled=False,
        runs_dir=str(tmp_path / "runs"),
        lock_file=str(tmp_path / "lock"),
        stop_file=str(tmp_path / "stop"),
    )
    monkeypatch.setattr(loop.backpressure, "allows", lambda *_, **__: True)
    normal = loop.run(config)
    assert "experimental_neuronal_turn" not in normal["live_scheduler"]["jobs"]
    assert calls == []

    config.dry_run = True
    dry = loop.run(config, experimental_neuron_turn=turn)
    assert "experimental_neuronal_turn" not in dry["live_scheduler"]["jobs"]
    assert calls == []

    config.dry_run = False
    monkeypatch.setattr(loop.backpressure, "allows", lambda *_, **__: False)
    blocked = loop.run(config, experimental_neuron_turn=turn)
    assert blocked["experimental_neuron_turn"]["status"] == "deferred"
    assert calls == []

    def sample_pressure(state):
        def allows(*args, **kwargs):
            loop.backpressure.last_snapshot = backpressure.PressureSnapshot(
                state, (), 4096, 10000, 35
            )
            return True

        return allows

    monkeypatch.setattr(loop.backpressure, "allows", sample_pressure("observe_only"))
    limited = loop.run(config, experimental_neuron_turn=turn)
    assert limited["experimental_neuron_turn"]["reason"] == "metabolic_pressure"
    assert calls == []

    monkeypatch.setattr(loop.backpressure, "allows", sample_pressure("normal"))
    with monkeypatch.context() as patch:
        patch.setattr(loop.live_heartbeat, "snapshot", lambda: {"status": "stalled"})
        stalled = loop.run(config, experimental_neuron_turn=turn)
    assert stalled["experimental_neuron_turn"]["reason"] == "heartbeat"
    assert calls == []

    allowed = loop.run(config, experimental_neuron_turn=turn)
    assert allowed["experimental_neuron_turn"]["status"] == "observed"
    assert (
        allowed["live_scheduler"]["jobs"]["experimental_neuronal_turn"]["run_count"]
        == 1
    )
    assert calls == ["tick"]
