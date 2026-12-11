from __future__ import annotations

import json
from pathlib import Path

from triade.runtime.atomic_completion import AtomicCompletionCoordinator
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore


def _prepared(tmp_path: Path):
    db_path = tmp_path / "tasks.db"
    store = AutonomousTaskStore(db_path)
    task = store.enqueue("pulse_check", {}, idempotency_key="atomic")
    claimed = store.claim("worker")
    assert claimed
    artifacts = CanonicalTaskArtifacts(tmp_path / "run", task["task_id"])
    staging = artifacts.staging_path()
    artifacts.finalize(
        task=task,
        execution={},
        result={"status": "completed"},
        worker_id="worker",
        lease_generation=claimed["lease_generation"],
        payload_hash=task["payload_hash"],
        status="completed",
        target_path=staging,
    )
    return store, task, claimed, artifacts, staging


def test_failure_before_artifact_write(tmp_path: Path) -> None:
    artifacts = CanonicalTaskArtifacts(tmp_path / "run", "task-real")
    staging = artifacts.staging_path()
    assert not (staging / "result.json").exists()
    assert not artifacts.path.exists()


def test_failure_after_artifact_write_before_db(tmp_path: Path, monkeypatch) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)
    monkeypatch.setattr(store, "prepare_completion", lambda *args, **kwargs: False)
    assert not AtomicCompletionCoordinator(store).complete(
        task_id=task["task_id"],
        worker_id="worker",
        lease_generation=claimed["lease_generation"],
        artifacts=artifacts,
        staging_path=staging,
    )
    assert store.get(task["task_id"])["status"] == "leased"
    assert staging.exists()


def test_failure_after_db_before_final_rename(tmp_path: Path, monkeypatch) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)
    monkeypatch.setattr(
        artifacts, "publish", lambda _path: (_ for _ in ()).throw(OSError("rename"))
    )
    assert not AtomicCompletionCoordinator(store).complete(
        task_id=task["task_id"],
        worker_id="worker",
        lease_generation=claimed["lease_generation"],
        artifacts=artifacts,
        staging_path=staging,
    )
    assert store.get(task["task_id"])["status"] == "completion_uncertain"


def test_completion_uncertain_is_reconciled(tmp_path: Path) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)
    assert store.prepare_completion(
        task["task_id"],
        "worker",
        claimed["lease_generation"],
        str(artifacts.path / "result.json"),
    )
    artifacts.publish(staging)
    result = store.reconcile_uncertain_completions()
    # `dead_lettered` cuenta las que no tienen artefacto y por tanto no pueden
    # resolverse; antes se quedaban en `completion_uncertain` indefinidamente.
    assert result == {"completed": 1, "still_uncertain": 0, "dead_lettered": 0}
    completed = store.get(task["task_id"])
    assert completed["status"] == "completed"
    assert completed["last_error"] is None
    assert completed["heartbeat_at"] is None


def test_event_failure_does_not_create_false_success(tmp_path: Path) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)

    def fail_event() -> None:
        raise RuntimeError("event unavailable")

    assert not AtomicCompletionCoordinator(store).complete(
        task_id=task["task_id"],
        worker_id="worker",
        lease_generation=claimed["lease_generation"],
        artifacts=artifacts,
        staging_path=staging,
        event_recorder=fail_event,
    )
    assert store.get(task["task_id"])["status"] == "completion_uncertain"


def test_db_failure_does_not_create_false_success(tmp_path: Path, monkeypatch) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)
    monkeypatch.setattr(store, "finalize_completion", lambda *args, **kwargs: False)
    assert not AtomicCompletionCoordinator(store).complete(
        task_id=task["task_id"],
        worker_id="worker",
        lease_generation=claimed["lease_generation"],
        artifacts=artifacts,
        staging_path=staging,
    )
    assert store.get(task["task_id"])["status"] == "completion_uncertain"
    assert artifacts.path.exists()


def test_incomplete_or_foreign_bundle_never_prepares_completion(tmp_path: Path) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)
    manifest_path = staging / "manifest.json"
    original = json.loads(manifest_path.read_text(encoding="utf-8"))
    for changes in (
        {"artifact_hashes": {"result.json": original["result_hash"]}},
        {"task_id": "foreign"},
        {"worker_id": "foreign"},
        {"lease_generation": True},
        {"payload_hash": "foreign"},
        {"status": "observed"},
        {"result_hash": "foreign"},
    ):
        manifest_path.write_text(json.dumps({**original, **changes}), encoding="utf-8")
        assert not AtomicCompletionCoordinator(store).complete(
            task_id=task["task_id"],
            worker_id="worker",
            lease_generation=claimed["lease_generation"],
            artifacts=artifacts,
            staging_path=staging,
        )
        assert store.get(task["task_id"])["status"] == "leased"
        assert not artifacts.path.exists()
    manifest_path.write_text(json.dumps(original), encoding="utf-8")
    assert AtomicCompletionCoordinator(store).complete(
        task_id=task["task_id"],
        worker_id="worker",
        lease_generation=claimed["lease_generation"],
        artifacts=artifacts,
        staging_path=staging,
    )
    assert store.get(task["task_id"])["status"] == "completed"


def test_recovery_rejects_altered_bundle_without_reexecuting(tmp_path: Path) -> None:
    store, task, claimed, artifacts, staging = _prepared(tmp_path)
    ident = task["task_id"]
    generation = claimed["lease_generation"]
    result = artifacts.path / "result.json"
    assert store.prepare_completion(ident, "worker", generation, str(result))
    artifacts.publish(staging)
    (artifacts.path / "evidence.json").write_text("{}", encoding="utf-8")
    assert not store.finalize_completion(ident, "worker", generation, str(result))
    report = AutonomousTaskStore(
        tmp_path / "tasks.db"
    ).reconcile_uncertain_completions()
    assert report == {"completed": 0, "still_uncertain": 0, "dead_lettered": 1}
    assert store.get(ident)["status"] == "dead_letter"
    assert "uncertain_invalid_artifact" in store.get(ident)["last_error"]
    assert store.claim_task(ident, "worker") is None
