"""F1.6.2c: execute only an existing receipt-bound laboratory mission."""

import fcntl
import json
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from f1_central_inline_probe import PublicationFixture
from f1_metabolic_direction_probe import SensorFixture, select_need
from f1_metabolic_dispatch_probe import dispatch
from metabolic_continuity import tick
from mobile_governor import admission

from triade.constitution.mobile_authority import review_mobile_task
from triade.runtime.atomic_completion import AtomicCompletionCoordinator
from triade.runtime.cancellation import CancellationRequested, CancellationToken
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers.concurrency import ConcurrencySettings, RunningTaskRegistry


def execute(directory, cycle_id, host):
    """Read the actual metabolic ledger; do not create a replacement task."""
    base = {"status": "BLOCKED", "mission_verified": False, "production": False}
    root = Path(directory).resolve()
    queue = root / "worker-probe-v1"
    db = root / "metabolic.sqlite3"
    if not db.is_file() or not (queue / "queue.db").is_file():
        return {**base, "reason": "missing_queued_mission"}
    owner = threading.get_ident()

    def allowed():
        try:
            review = review_mobile_task("pulse_check", host)
            reading = json.loads(str(host.readResources()))
            age = reading.get("ageMillis")
            return (
                threading.get_ident() == owner
                and review["admitted"] is True
                and type(age) is int
                and 0 <= age <= 5000
                and admission(reading)["status"] == "PASS"
            )
        except Exception:  # noqa: BLE001 - host failures deny execution
            return False

    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {**base, "reason": "ledger_busy"}
        selected = select_need(root, cycle_id, host)
        if selected["status"] != "PROPOSED" or not allowed():
            return {**base, "reason": "need_or_authority_invalid"}
        candidate = selected["candidate"]
        store = AutonomousTaskStore(queue / "queue.db")
        with closing(sqlite3.connect(queue / "queue.db")) as con:
            row = con.execute(
                "SELECT task_id FROM autonomous_tasks WHERE idempotency_key=?",
                (candidate["idempotency_key"],),
            ).fetchone()
        if row is None:
            return {**base, "reason": "missing_queued_mission"}
        ident = row[0]
        task = store.get(ident)
        payload = task["payload"]
        if (
            task["task_type"] != "pulse_check"
            or set(payload)
            != {"scope", "cycle_id", "receipt_id", "central_run_id"}
            or payload["scope"] != "isolated_metabolic_mission"
            or payload["cycle_id"] != cycle_id
            or payload["receipt_id"] != candidate["receipt_id"]
            or not isinstance(payload["central_run_id"], str)
            or not payload["central_run_id"].startswith("run-")
            or task["payload_hash"] != store.payload_hash(payload)
        ):
            return {**base, "reason": "task_contract_invalid"}
        expected = {
            **payload,
            "status": "completed",
            "task_id": ident,
            "quick_check": "ok",
            "foreign_keys_ok": True,
        }

        def verified_result(task):
            bundle = CanonicalTaskArtifacts(queue, ident, attempt=task["attempt"])
            try:
                bundle.verify()
                ref = bundle.path / "result.json"
                manifest = json.loads((bundle.path / "manifest.json").read_text())
                return (
                    task["status"] == "completed"
                    and task["result_ref"] == str(ref)
                    and manifest["payload_hash"] == task["payload_hash"]
                    and manifest["lease_generation"] == task["lease_generation"]
                    and manifest["status"] == "completed"
                    and json.loads(ref.read_text()) == expected
                )
            except (OSError, ValueError, KeyError, TypeError):
                return False

        def success(reused):
            return {
                **base,
                "status": "PASS",
                "mission_verified": True,
                "task_id": ident,
                "central_run_id": payload["central_run_id"],
                "receipt_id": payload["receipt_id"],
                "reused": reused,
            }

        if task["status"] == "completed":
            return (
                success(True)
                if verified_result(task)
                else {**base, "reason": "completed_evidence_invalid"}
            )
        if not allowed():
            return {**base, "reason": "authority_changed"}
        worker = "metabolic-lab-" + uuid4().hex
        lease = store.claim_task(ident, worker)
        if lease is None:
            return {**base, "reason": "not_claimable"}
        generation = lease["lease_generation"]
        registry = RunningTaskRegistry(ConcurrencySettings.serial())
        assert registry.try_admit(
            ident, "pulse_check", lease_generation=generation
        ).admitted
        bundle = CanonicalTaskArtifacts(queue, ident, attempt=lease["attempt"])
        stage = bundle.staging_path()
        token = CancellationToken(lambda: not allowed())
        try:
            if not allowed():
                store.defer_unstarted(ident, worker, generation, "authority_changed")
                return {**base, "reason": "before_start"}
            if not store.start_live(ident, worker, generation):
                return {**base, "reason": "start_denied"}
            token.checkpoint()
            deadline = time.monotonic() + 2.0
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
                con.execute("PRAGMA query_only=ON")
                con.set_progress_handler(
                    lambda: int(time.monotonic() >= deadline or token.cancelled),
                    1000,
                )
                integrity = con.execute("PRAGMA quick_check").fetchall()
                foreign = con.execute("PRAGMA foreign_key_check").fetchone()
            if integrity != [("ok",)] or foreign is not None:
                raise ValueError("ledger_integrity")
            token.checkpoint()
            bundle.finalize(
                task=lease,
                execution={"scope": payload["scope"], "evidence": ["result.json"]},
                result=expected,
                worker_id=worker,
                lease_generation=generation,
                payload_hash=lease["payload_hash"],
                status="completed",
                target_path=stage,
            )
            token.checkpoint()

            def publish(source, target):
                try:
                    return (
                        allowed()
                        and host.publishWorkerProbeBundle(str(source), str(target))
                        is True
                    )
                except Exception:  # noqa: BLE001 - bridge failures never fall back
                    return False

            complete = AtomicCompletionCoordinator(store).complete(
                task_id=ident,
                worker_id=worker,
                lease_generation=generation,
                artifacts=bundle,
                staging_path=stage,
                publisher=publish,
            )
            if not complete:
                if stage.exists():
                    bundle.quarantine(stage, queue / "quarantine")
                store.reconcile_uncertain_completions()
                return {**base, "reason": "completion_not_confirmed"}
            if not verified_result(store.get(ident)):
                return {**base, "reason": "completed_evidence_invalid"}
            return success(False)
        except (CancellationRequested, sqlite3.Error, OSError, ValueError) as exc:
            store.cancel(ident, worker, generation, type(exc).__name__)
            if stage.exists():
                bundle.quarantine(stage, queue / "quarantine")
            return {**base, "reason": "cancelled_or_failed"}
        finally:
            registry.release(ident)


class DeniedPublisher(PublicationFixture):
    def publishWorkerProbeBundle(self, staged, target):
        self.permission = False
        return False


def run(package):
    import triade.runtime.atomic_completion as atomic

    expected = package / "triade/runtime/atomic_completion.py"
    assert Path(atomic.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-metabolic-execution-") as directory:
        root = Path(directory)
        host = PublicationFixture()
        cycle = tick(root, SensorFixture())["cycle_id"]
        assert execute(root, cycle, host)["reason"] == "missing_queued_mission"
        queued = dispatch(root, cycle, host)
        db = root / "worker-probe-v1" / "queue.db"
        store = AutonomousTaskStore(db)
        before = (root / "metabolic.sqlite3").read_bytes()
        denied = execute(root, cycle, PublicationFixture(allowed=False))
        assert denied["status"] == "BLOCKED"
        assert store.get(queued["task_id"])["attempt"] == 0
        completed = execute(root, cycle, host)
        assert completed["status"] == "PASS", completed
        assert completed["task_id"] == queued["task_id"]
        assert completed["central_run_id"] == queued["central_run_id"]
        repeated = execute(root, cycle, PublicationFixture())
        assert repeated["reused"] and repeated["task_id"] == completed["task_id"]
        assert host.published == 1
        assert store.get(queued["task_id"])["attempt"] == 1
        assert (root / "metabolic.sqlite3").read_bytes() == before
        ref = Path(store.get(queued["task_id"])["result_ref"])
        ref.write_text("{}")
        assert execute(root, cycle, host)["reason"] == "completed_evidence_invalid"
        next_cycle = tick(root, SensorFixture())["cycle_id"]
        assert execute(root, cycle, host)["status"] == "BLOCKED"
        queued = dispatch(root, next_cycle, host)
        blocked = execute(root, next_cycle, DeniedPublisher())
        assert blocked["status"] == "BLOCKED"
        assert store.get(queued["task_id"])["status"] == "dead_letter"
        assert not (db.parent / "tasks" / queued["task_id"]).exists()
        return {
            "status": "PASS",
            "scope": "isolated_existing_metabolic_mission_execution",
            "same_task_and_central_identity": True,
            "actual_ledger_read_only": True,
            "repeat_without_execution": True,
            "tampered_evidence_denied": True,
            "revoked_publication_denied": True,
            "native_authority_authenticated": False,
            "full_worker_loop": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
