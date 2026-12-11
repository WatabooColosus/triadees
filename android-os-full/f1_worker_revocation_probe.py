"""F1.5.3a: cooperative revocation before canonical publication, host only."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_worker_admission_probe import FixtureHost
from f1_worker_mission_probe import READING, eligible, observe_database

from triade.runtime import atomic_completion, cancellation
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers import concurrency

WORKER = "f1-revocation-lab"


class BrokenHost(FixtureHost):
    def allowed(self):
        raise RuntimeError("bridge unavailable")


def checkpoint_denied(token):
    try:
        token.checkpoint()
    except cancellation.CancellationRequested:
        return
    raise AssertionError("revocation ignored")


def reserve(store, registry, label):
    task = store.enqueue("pulse_check", {}, idempotency_key=label)
    ident = task["task_id"]
    lease = store.claim_task(ident, WORKER)
    assert lease is not None
    generation = lease["lease_generation"]
    decision = registry.try_admit(ident, "pulse_check", lease_generation=generation)
    assert decision.admitted
    return lease


def run(package):
    expected = package / "triade/runtime/cancellation.py"
    assert Path(cancellation.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-revocation-") as folder:
        root = Path(folder)
        db = root / "queue.db"
        store = AutonomousTaskStore(db)
        settings = concurrency.ConcurrencySettings.serial()
        registry = concurrency.RunningTaskRegistry(settings)
        for label in ("revoked", "foreground", "bridge_error", "low_energy", "local"):
            host = FixtureHost()
            reading = dict(READING)
            state = {"host": host, "reading": reading}
            token = cancellation.CancellationToken(
                lambda state=state: not eligible(state["host"], state["reading"])
            )
            token.checkpoint()
            lease = reserve(store, registry, label)
            ident = lease["task_id"]
            generation = lease["lease_generation"]
            bundle = CanonicalTaskArtifacts(root / "runs", ident)
            stage = bundle.staging_path()
            try:
                if label == "foreground":
                    host.foreground = True
                    checkpoint_denied(token)
                    assert store.defer_unstarted(
                        ident, WORKER, generation, "interactive_priority"
                    )
                    assert store.get(ident)["attempt"] == 0
                    assert store.get(ident)["status"] == "deferred"
                    assert not stage.exists()
                    continue
                assert store.start_live(ident, WORKER, generation)
                token.checkpoint()
                observation = observe_database(db)
                bundle.finalize(
                    task=lease,
                    execution={"scope": "unpublished_lab_observation"},
                    result={"status": "completed", "observation": observation},
                    worker_id=WORKER,
                    lease_generation=generation,
                    payload_hash=lease["payload_hash"],
                    status="completed",
                    target_path=stage,
                )
                # Deterministic fault injection at the pre-publication checkpoint.
                if label == "revoked":
                    host.permission = False
                elif label == "bridge_error":
                    state["host"] = BrokenHost()
                elif label == "low_energy":
                    reading["batteryPercent"] = 20
                else:
                    token.cancel()
                checkpoint_denied(token)
                assert store.cancel(ident, WORKER, generation, label)
                coordinator = atomic_completion.AtomicCompletionCoordinator(store)
                assert not coordinator.complete(
                    task_id=ident,
                    worker_id=WORKER,
                    lease_generation=generation,
                    artifacts=bundle,
                    staging_path=stage,
                )
                assert not bundle.path.exists()
                quarantined = bundle.quarantine(stage, root / "quarantine")
                assert quarantined.is_dir() and not stage.exists()
                reopened = AutonomousTaskStore(db)
                assert reopened.get(ident)["status"] == "cancelled"
                assert reopened.claim_task(ident, WORKER) is None
            finally:
                assert registry.release(ident).lease_generation == generation
            assert registry.running_count() == 0
        assert registry.running_count() == 0
        return {
            "status": "PASS",
            "scope": "host_cooperative_revocation_checkpoint",
            "denial_cases": 5,
            "foreground_deferred_without_attempt": True,
            "cancelled_staging_never_published": True,
            "canonical_registry_released": True,
            "terminal_cancellation_persisted": True,
            "native_authority_authenticated": False,
            "native_atomic_publication_guard": False,
            "full_worker_loop": False,
            "android_physical": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
