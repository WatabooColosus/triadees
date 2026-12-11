"""Exercise original atomic completion in the generated host probe package."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.runtime import atomic_completion
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore


def run(package):
    assert Path(atomic_completion.__file__).resolve() == (
        package / "triade/runtime/atomic_completion.py"
    ).resolve()
    with TemporaryDirectory(prefix="f1-atomic-") as directory:
        root = Path(directory)
        store = AutonomousTaskStore(root / "tasks.db")
        task = store.enqueue("pulse_check", {}, idempotency_key="atomic")
        ident = task["task_id"]
        claim = store.claim_task(ident, "fixture")
        assert claim is not None
        generation = claim["lease_generation"]
        artifacts = CanonicalTaskArtifacts(root / "run", ident)
        staging = artifacts.staging_path()
        artifacts.finalize(
            task=task,
            execution={},
            result={"status": "completed"},
            worker_id="fixture",
            lease_generation=generation,
            payload_hash=task["payload_hash"],
            status="completed",
            target_path=staging,
        )
        coordinator = atomic_completion.AtomicCompletionCoordinator(store)
        args = {
            "task_id": ident,
            "worker_id": "fixture",
            "lease_generation": generation,
            "artifacts": artifacts,
            "staging_path": staging,
        }
        path = staging / "manifest.json"
        original = path.read_text(encoding="utf-8")
        manifest = json.loads(original)
        manifest["artifact_hashes"] = {"result.json": manifest["result_hash"]}
        path.write_text(json.dumps(manifest), encoding="utf-8")
        assert not coordinator.complete(**args)
        assert store.get(ident)["status"] == "leased"
        path.write_text(original, encoding="utf-8")
        assert coordinator.complete(**args)
        assert not coordinator.complete(**args)
        artifacts.verify()
        assert AutonomousTaskStore(root / "tasks.db").get(ident)["status"] == "completed"
        return {
            "status": "PASS",
            "scope": "generated_host_atomic_completion_fixture",
            "incomplete_manifest_rejected": True,
            "valid_completion_persisted": True,
            "duplicate_completion_rejected": True,
            "full_worker_loop": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
