"""CI-only Android inline mission using original runtime components."""

import json
import threading
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from mobile_governor import admission

from triade.constitution.mobile_authority import review_mobile_task
from triade.db import sqlite3
from triade.runtime.atomic_completion import AtomicCompletionCoordinator
from triade.runtime.cancellation import CancellationRequested, CancellationToken
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers.concurrency import ConcurrencySettings, RunningTaskRegistry


def certify(root, host, *, central_run_id=None):
    """Only a fixed lab observation. No model, user data or generic dispatch."""
    root = Path(str(root)).resolve()
    if root.name != "worker-probe-v1":
        raise ValueError("unexpected_probe_root")
    if central_run_id is not None and (
        not isinstance(central_run_id, str) or not central_run_id.startswith("run-")
    ):
        raise ValueError("invalid_central_run_id")
    owner = threading.get_ident()

    def allowed():
        try:
            policy = review_mobile_task("pulse_check", host)
            reading = json.loads(str(host.readResources()))
            return (
                threading.get_ident() == owner
                and policy["admitted"]
                and not policy["execution_authorized"]
                and type(reading.get("ageMillis")) is int
                and 0 <= reading["ageMillis"] <= 5000
                and admission(reading)["status"] == "PASS"
            )
        except Exception:  # noqa: BLE001 - native failures deny admission
            return False

    if not allowed():
        return json.dumps({"status": "BLOCKED", "reason": "native_admission"})
    root.mkdir(parents=True, exist_ok=True)
    db = root / "queue.db"
    store = AutonomousTaskStore(db)
    worker = "android-ci-" + uuid4().hex
    payload = {"central_run_id": central_run_id} if central_run_id else {}
    task = store.enqueue("pulse_check", payload, idempotency_key=worker)
    ident = task["task_id"]
    lease = store.claim_task(ident, worker)
    assert lease is not None
    generation = lease["lease_generation"]
    registry = RunningTaskRegistry(ConcurrencySettings.serial())
    assert registry.try_admit(
        ident, "pulse_check", lease_generation=generation
    ).admitted
    bundle = CanonicalTaskArtifacts(root, ident, attempt=lease["attempt"])
    stage = bundle.staging_path()
    token = CancellationToken(lambda: not allowed())
    try:
        if not allowed():
            assert store.defer_unstarted(ident, worker, generation, "admission_changed")
            return json.dumps({"status": "BLOCKED", "reason": "before_start"})
        assert store.start_live(ident, worker, generation)
        token.checkpoint()
        with closing(sqlite3.connect(db)) as con:
            con.execute("PRAGMA query_only=ON")
            integrity = con.execute("PRAGMA quick_check").fetchall()
            foreign = con.execute("PRAGMA foreign_key_check").fetchall()
        assert [row[0] for row in integrity] == ["ok"] and not foreign
        token.checkpoint()
        result = {
            "status": "completed",
            "scope": "android_ci_inline_sqlite_observation",
            "quick_check": "ok",
            "foreign_keys_ok": True,
            "central_run_id": central_run_id,
        }
        bundle.finalize(
            task=lease,
            execution={"scope": result["scope"], "evidence": ["result.json"]},
            result=result,
            worker_id=worker,
            lease_generation=generation,
            payload_hash=lease["payload_hash"],
            status="completed",
            target_path=stage,
        )
        token.checkpoint()

        def publish(source, target):
            return (
                allowed()
                and host.publishWorkerProbeBundle(str(source), str(target)) is True
            )

        completed = AtomicCompletionCoordinator(store).complete(
            task_id=ident,
            worker_id=worker,
            lease_generation=generation,
            artifacts=bundle,
            staging_path=stage,
            publisher=publish,
        )
        if not completed:
            if stage.exists():
                bundle.quarantine(stage, root / "quarantine")
            store.reconcile_uncertain_completions()
            return json.dumps({"status": "BLOCKED", "reason": "publication_denied"})
        bundle.verify()
        persisted = AutonomousTaskStore(db).get(ident)
        assert persisted["status"] == "completed"
        assert persisted["payload"] == payload
        assert json.loads(Path(persisted["result_ref"]).read_text()) == result
    except CancellationRequested:
        assert store.cancel(ident, worker, generation, "native_admission_changed")
        if stage.exists():
            bundle.quarantine(stage, root / "quarantine")
        return json.dumps({"status": "BLOCKED", "reason": "cancelled"})
    finally:
        assert registry.release(ident).lease_generation == generation
    assert registry.running_count() == 0
    return json.dumps(
        {
            "status": "PASS",
            "task_id": ident,
            "central_run_id": central_run_id,
            "native_publication": True,
            "canonical_completion": True,
            "same_thread": True,
            "full_worker_loop": False,
            "production": False,
        }
    )
