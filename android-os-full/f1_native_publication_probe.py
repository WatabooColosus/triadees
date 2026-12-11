"""F1.5.3b: guarded publication protocol with a host-only bridge fixture."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.runtime import atomic_completion
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore

WORKER = "f1-native-publication-fixture"


def native_publisher(host):
    """Trusted caller adapter; never grants authority or falls back to Python."""

    def publish(staged, target):
        try:
            return host.publishWorkerProbeBundle(str(staged), str(target)) is True
        except Exception:  # noqa: BLE001 - foreign bridge failure denies publication
            return False

    return publish


class BridgeFixture:
    def __init__(self, mode, artifacts, store, ident):
        self.mode = mode
        self.artifacts = artifacts
        self.store = store
        self.ident = ident
        self.calls = 0

    def publishWorkerProbeBundle(self, staged, target):  # noqa: N802
        self.calls += 1
        assert self.store.get(self.ident)["status"] == "completion_uncertain"
        assert Path(target) == self.artifacts.path
        if self.mode == "revoked":
            return False
        if self.mode == "bridge_error":
            raise OSError("bridge unavailable")
        if self.mode == "false_success":
            return True
        self.artifacts.publish(Path(staged))
        if self.mode == "crash_after_publish":
            raise OSError("ack lost")
        return True


def run(package):
    expected = package / "triade/runtime/atomic_completion.py"
    assert Path(atomic_completion.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-native-publication-") as folder:
        root = Path(folder)
        db = root / "queue.db"
        store = AutonomousTaskStore(db)
        coordinator = atomic_completion.AtomicCompletionCoordinator(store)
        for mode in (
            "revoked",
            "bridge_error",
            "false_success",
            "allowed",
            "crash_after_publish",
        ):
            task = store.enqueue("pulse_check", {}, idempotency_key=mode)
            ident = task["task_id"]
            lease = store.claim_task(ident, WORKER)
            assert lease is not None
            generation = lease["lease_generation"]
            assert store.start_live(ident, WORKER, generation)
            artifacts = CanonicalTaskArtifacts(root / "worker-probe-v1", ident)
            stage = artifacts.staging_path()
            artifacts.finalize(
                task=lease,
                execution={"scope": "host_publication_protocol_fixture"},
                result={"status": "completed"},
                worker_id=WORKER,
                lease_generation=generation,
                payload_hash=lease["payload_hash"],
                status="completed",
                target_path=stage,
            )
            host = BridgeFixture(mode, artifacts, store, ident)
            args = {
                "task_id": ident,
                "worker_id": WORKER,
                "artifacts": artifacts,
                "staging_path": stage,
                "publisher": native_publisher(host),
            }
            assert not coordinator.complete(**args, lease_generation=generation + 1)
            assert host.calls == 0
            completed = coordinator.complete(**args, lease_generation=generation)
            assert completed is (mode == "allowed")
            assert host.calls == 1
            published = mode in ("allowed", "crash_after_publish")
            assert artifacts.path.exists() is published
            if not published:
                assert stage.is_dir()
                artifacts.quarantine(stage, root / "quarantine")
            reopened = AutonomousTaskStore(db)
            recovery = reopened.reconcile_uncertain_completions()
            assert recovery["completed"] == int(mode == "crash_after_publish")
            assert recovery["dead_lettered"] == int(not published)
            assert recovery["still_uncertain"] == 0
            terminal = "completed" if published else "dead_letter"
            assert reopened.get(ident)["status"] == terminal
            assert reopened.claim_task(ident, WORKER) is None
            if published:
                artifacts.verify()
        return {
            "status": "PASS",
            "scope": "host_guarded_publisher_protocol",
            "cases": 5,
            "denied_publication_never_falls_back": True,
            "stale_generation_never_calls_bridge": True,
            "false_success_rejected": True,
            "lost_ack_reconciled_without_reexecution": True,
            "native_bridge_executed": False,
            "native_authority_authenticated": False,
            "full_worker_loop": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
