"""F1.5.2: execute one bounded host observation through canonical components."""

import hashlib
import json
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_worker_admission_probe import FixtureHost
from mobile_governor import admission

from triade.constitution.mobile_authority import review_mobile_task
from triade.db import sqlite3
from triade.runtime import atomic_completion, effect_rules
from triade.runtime.task_artifacts import AtomicArtifactWriter, CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers import concurrency

WORKER = "f1-host-observation"
READING = {
    "ramMiB": 3072,
    "diskGiB": 10,
    "thermal": 0,
    "batteryPercent": 80,
    "charging": False,
    "cpuCount": 8,
    "lowMemory": False,
    "powerSave": False,
}


def eligible(host, reading):
    policy = review_mobile_task("pulse_check", host)
    assert policy["execution_authorized"] is False
    return policy["admitted"] and admission(reading)["status"] == "PASS"


def observe_database(db):
    # Real read-only observation of a disposable lab DB, not Android telemetry.
    with closing(sqlite3.connect(db)) as con:
        con.execute("PRAGMA query_only=ON")
        integrity = [row[0] for row in con.execute("PRAGMA quick_check")]
        violations = con.execute("PRAGMA foreign_key_check").fetchall()
    assert integrity == ["ok"] and not violations
    return {"quick_check": integrity, "foreign_key_violations": len(violations)}


def run(package):
    for module, relative in (
        (concurrency, "triade/workers/concurrency.py"),
        (atomic_completion, "triade/runtime/atomic_completion.py"),
        (effect_rules, "triade/runtime/effect_rules.py"),
    ):
        assert Path(module.__file__).resolve() == (package / relative).resolve()
    with TemporaryDirectory(prefix="f1-mission-") as folder:
        root = Path(folder)
        db = root / "queue.db"
        store = AutonomousTaskStore(db)
        task = store.enqueue("pulse_check", {}, idempotency_key="bounded-observation")
        ident = task["task_id"]
        other = store.enqueue("pulse_check", {}, idempotency_key="contender")
        other_id = other["task_id"]
        for host, reading in (
            (None, READING),
            (FixtureHost(False), READING),
            (FixtureHost(foreground=True), READING),
            (FixtureHost(), {**READING, "thermal": 4}),
            (FixtureHost(), {**READING, "batteryPercent": 20}),
        ):
            assert not eligible(host, reading)
            assert store.get(ident)["status"] == "pending"
        assert eligible(FixtureHost(), READING)
        registry = concurrency.RunningTaskRegistry(
            concurrency.ConcurrencySettings.serial()
        )
        lease = store.claim_task(ident, WORKER)
        assert lease is not None
        generation = lease["lease_generation"]
        assert registry.try_admit(
            ident, "pulse_check", lease_generation=generation
        ).admitted
        try:
            assert store.claim_task(ident, "other") is None
            contender = store.claim_task(other_id, "other")
            assert contender is not None
            second_generation = contender["lease_generation"]
            denial = registry.try_admit(
                other_id, "pulse_check", lease_generation=second_generation
            )
            assert not denial.admitted and denial.reason == "global_limit"
            assert store.defer_unstarted(
                other_id, "other", second_generation, "concurrency:global_limit"
            )
            assert store.get(other_id)["attempt"] == 0
            assert store.get(other_id)["status"] == "deferred"
            assert store.start(ident, WORKER, generation)
            observation = observe_database(db)
            raw = json.dumps(observation, sort_keys=True).encode("utf-8")
            target = root / "pulse-observation.json"
            AtomicArtifactWriter.write_bytes(target, raw)
            digest = hashlib.sha256(raw).hexdigest()
            receipt = effect_rules.observe_file_effect(target, digest)
            assert receipt["verified"] is True
            execution = {
                "status": "completed",
                "executed": True,
                "effect_applied": True,
                "evidence": receipt["evidence_refs"],
                "postconditions": {"effect_expected": True, "artifact_required": True},
                "receipt_verified": True,
                "artifacts": [str(target)],
                "observation_justification": None,
            }
            effect_rules.require_execution_truth(**execution)
            result = {
                "status": "completed",
                "observation": observation,
                "observation_sha256": digest,
                "scope": "isolated_host_database_observation",
                "native_execution_authorized": False,
            }
            artifacts = CanonicalTaskArtifacts(root / "runs", ident)
            stage = artifacts.staging_path()
            artifacts.finalize(
                task=lease,
                execution=execution,
                result=result,
                worker_id=WORKER,
                lease_generation=generation,
                payload_hash=lease["payload_hash"],
                status="completed",
                target_path=stage,
            )
            coordinator = atomic_completion.AtomicCompletionCoordinator(store)
            args = {
                "task_id": ident,
                "worker_id": WORKER,
                "artifacts": artifacts,
                "staging_path": stage,
            }
            assert not coordinator.complete(**args, lease_generation=generation + 1)
            assert coordinator.complete(**args, lease_generation=generation)
            assert not coordinator.complete(**args, lease_generation=generation)
            artifacts.verify()
            reopened = AutonomousTaskStore(db)
            persisted = reopened.get(ident)
            assert persisted["status"] == "completed"
            assert reopened.claim_task(ident, WORKER) is None
            saved = json.loads(
                Path(persisted["result_ref"]).read_text(encoding="utf-8")
            )
            assert saved == result
            assert json.loads(target.read_bytes()) == saved["observation"]
            assert effect_rules.observe_file_effect(target, digest)["verified"]
        finally:
            assert registry.release(ident).lease_generation == generation
        assert registry.running_count() == 0
        return {
            "status": "PASS",
            "scope": "generated_host_canonical_mission",
            "observation": observation,
            "observation_sha256": digest,
            "real_host_sqlite_observation": True,
            "canonical_lease_registry_completion": True,
            "contender_deferred_without_attempt": True,
            "duplicate_and_stale_completion_rejected": True,
            "persisted_bundle_verified": True,
            "admission_fixture_denials": 5,
            "native_authority_authenticated": False,
            "desktop_pulse_handler_executed": False,
            "full_worker_loop": False,
            "android_physical": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
