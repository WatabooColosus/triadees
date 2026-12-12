"""Bounded resident maintenance candidate. No scheduler or activation hook."""

import fcntl
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from mobile_governor import admission

from triade.constitution.mobile_authority import review_mobile_task
from triade.core.central import Central
from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.core.safety import Safety
from triade.runtime.atomic_completion import AtomicCompletionCoordinator
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore

SCOPE = "canonical_resident_ledger_verification"


def admitted(host):
    try:
        if review_mobile_task("pulse_check", host)["admitted"] is not True:
            return False
        reading = json.loads(str(host.readResources()))
        age = reading.get("ageMillis")
        return (
            type(age) is int
            and 0 <= age <= 5000
            and admission(reading)["status"] == "PASS"
            and host.allowed() is True
            and host.foregroundPending() is False
        )
    except Exception:  # noqa: BLE001 - native boundary fails closed
        return False


def step(directory, cycle_id, host):
    base = {
        "status": "BLOCKED",
        "scope": SCOPE,
        "mission_verified": False,
        "full_worker_loop": False,
        "production_activated": False,
    }
    if not admitted(host) or type(cycle_id) is not int or cycle_id <= 0:
        return {**base, "reason": "admission_or_cycle"}
    root = Path(directory).resolve()
    db = root / "metabolic.sqlite3"
    if root.name != "resident-metabolism-v1" or not db.is_file():
        return {**base, "reason": "ledger_missing"}
    queue = root / "canonical-maintenance-v1"
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {**base, "reason": "ledger_busy"}
        try:
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
                latest = con.execute(
                    "SELECT max(cycle_id) FROM metabolic_cycle"
                ).fetchone()
                rows = con.execute(
                    "SELECT r.receipt_id FROM metabolic_receipts r "
                    "JOIN metabolic_needs n ON n.need_id=r.need_id "
                    "JOIN metabolic_cycle c ON c.cycle_id=r.cycle_id "
                    "WHERE r.cycle_id=? AND n.cycle_id=c.cycle_id "
                    "AND n.kind='health_check' AND n.status='completed' "
                    "AND r.stage='verify' AND r.status='passed' "
                    "AND c.status='completed'",
                    (cycle_id,),
                ).fetchall()
            if latest[0] != cycle_id or len(rows) != 1 or not rows[0][0]:
                return {**base, "reason": "receipt_unverified"}
            receipt = rows[0][0]
            packet = InputPacket(
                "Verificar integridad del registro metabólico.",
                source="trusted_maintenance_host",
                context={"cycle_id": cycle_id, "receipt_id": receipt},
            )
            signals = SignalPacket(
                packet.run_id, "maintenance", "neutral", "low", "low"
            )
            memory = MemoryPacket(packet.run_id)
            crystal = Crystal().regulate(signals, memory)
            plan = Central(model_client=None).plan(packet, signals, memory, crystal)
            safety = Safety().review(signals, plan, crystal, memory)
            if (
                plan.run_id != packet.run_id
                or safety.run_id != packet.run_id
                or plan.tools
                or safety.status != "approved"
                or safety.human_approval_required
                or not admitted(host)
            ):
                return {**base, "reason": "central_or_authority"}
            if queue.is_symlink() or queue.resolve() != queue:
                return {**base, "reason": "queue_path"}
            store = AutonomousTaskStore(queue / "queue.db")
            store.reconcile_uncertain_completions()
            store.recover_expired()
            payload = {
                "scope": SCOPE,
                "cycle_id": cycle_id,
                "receipt_id": receipt,
                "central_run_id": packet.run_id,
            }
            task = store.enqueue(
                "pulse_check",
                payload,
                idempotency_key="canonical-resident:" + str(receipt),
                max_attempts=2,
            )
            persisted = task["payload"]
            if (
                task["task_type"] != "pulse_check"
                or set(persisted) != set(payload)
                or any(
                    persisted[key] != payload[key]
                    for key in payload
                    if key != "central_run_id"
                )
                or not isinstance(persisted["central_run_id"], str)
                or not persisted["central_run_id"].startswith("run-")
                or task["payload_hash"] != store.payload_hash(persisted)
            ):
                return {**base, "reason": "task_contract"}
            return _execute(store, queue, db, task, host, base)
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            return {**base, "reason": "ledger_or_queue_error"}


def _execute(store, queue, db, task, host, base):
    ident = task["task_id"]
    expected = {
        **task["payload"],
        "task_id": ident,
        "status": "completed",
        "quick_check": "ok",
        "foreign_keys_ok": True,
    }

    def verified(row, reused):
        bundle = CanonicalTaskArtifacts(queue, ident, attempt=row["attempt"])
        result = bundle.path / "result.json"
        try:
            bundle.verify_completion(
                bundle.path, row, row["worker_id"], row["lease_generation"]
            )
            if (
                row["status"] != "completed"
                or row["result_ref"] != str(result)
                or json.loads(result.read_text()) != expected
                or not admitted(host)
            ):
                return {**base, "reason": "completion_unverified"}
        except (OSError, ValueError, KeyError, TypeError):
            return {**base, "reason": "completion_unverified"}
        return {
            **base,
            "status": "PASS",
            "mission_verified": True,
            "task_id": ident,
            "central_run_id": expected["central_run_id"],
            "receipt_id": expected["receipt_id"],
            "cycle_id": expected["cycle_id"],
            "artifact_sha256": bundle.sha256(bundle.path / "manifest.json"),
            "reused": reused,
        }

    if not admitted(host):
        return {**base, "reason": "authority_changed"}
    if task["status"] == "completed":
        return verified(task, True)
    worker = "canonical-resident-" + uuid4().hex
    lease = store.claim_task(ident, worker, lease_seconds=30)
    if lease is None:
        return {**base, "reason": "not_claimable"}
    generation = lease["lease_generation"]
    bundle = CanonicalTaskArtifacts(queue, ident, attempt=lease["attempt"])
    stage = bundle.staging_path()
    try:
        if not admitted(host):
            store.defer_unstarted(ident, worker, generation, "authority_changed")
            return {**base, "reason": "before_start"}
        if not store.start_live(ident, worker, generation):
            return {**base, "reason": "start_denied"}
        deadline = time.monotonic() + 2.0
        with closing(
            sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as con:
            con.set_progress_handler(
                lambda: int(time.monotonic() >= deadline or not admitted(host)), 1000
            )
            integrity = con.execute("PRAGMA quick_check").fetchall()
            foreign = con.execute("PRAGMA foreign_key_check").fetchone()
        if integrity != [("ok",)] or foreign is not None or not admitted(host):
            raise ValueError("integrity_or_authority")
        bundle.finalize(
            task=lease,
            execution={"scope": SCOPE, "evidence": ["result.json"]},
            result=expected,
            worker_id=worker,
            lease_generation=generation,
            payload_hash=lease["payload_hash"],
            status="completed",
            target_path=stage,
        )

        def publish(source, target):
            try:
                return (
                    admitted(host)
                    and host.publishCanonicalMaintenanceBundle(str(source), str(target))
                    is True
                )
            except Exception:  # noqa: BLE001 - no fallback publication
                return False

        if not AtomicCompletionCoordinator(store).complete(
            task_id=ident,
            worker_id=worker,
            lease_generation=generation,
            artifacts=bundle,
            staging_path=stage,
            publisher=publish,
        ):
            store.reconcile_uncertain_completions()
            return {**base, "reason": "completion_not_confirmed"}
        return verified(store.get(ident), False)
    except (sqlite3.Error, OSError, ValueError):
        store.cancel(ident, worker, generation, "integrity_or_authority")
        return {**base, "reason": "cancelled_or_failed"}
    finally:
        if stage.exists():
            bundle.quarantine(stage, queue / "quarantine")


def step_json(directory, cycle_id, host):
    """Native supervisor boundary; no user-provided task or model call."""
    return json.dumps(step(directory, cycle_id, host), sort_keys=True)
