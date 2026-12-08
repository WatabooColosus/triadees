"""Reusable bounded maintenance mission. No user data or arbitrary commands."""

import fcntl
import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from metabolic_continuity import tick
from mobile_governor import admission

from triade.db import sqlite3
from triade.runtime.task_leases import AutonomousTaskStore

SCOPE = "metabolic_ledger_verification"


def _evidence(path, task_id, cycle_id, receipt):
    if not path.is_file() or path.stat().st_size > 4096:
        return None
    raw = path.read_bytes()
    expected = {
        "scope": SCOPE,
        "task_id": task_id,
        "cycle_id": cycle_id,
        "receipt_id": receipt,
        "sqlite": "ok",
        "foreign_keys_ok": True,
    }
    try:
        if json.loads(raw) != expected:
            return None
    except (ValueError, UnicodeError):
        return None
    return hashlib.sha256(raw).hexdigest()


def execute(directory, cycle_id, *, permit=None):
    def permitted():
        return permit is None or permit() is True

    if not permitted():
        return {"status": "BLOCKED", "reason": "authorization_changed"}
    root = Path(directory).resolve()
    db = root / "metabolic.sqlite3"
    if not db.is_file() or type(cycle_id) is not int or cycle_id <= 0:
        return {"status": "BLOCKED", "reason": "missing_metabolic_cycle"}
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "BUSY", "reason": "metabolic_ledger_busy"}
        with sqlite3.connect(db, timeout=2) as con:
            row = con.execute(
                "SELECT r.receipt_id FROM metabolic_receipts r "
                "JOIN metabolic_needs n ON n.need_id=r.need_id "
                "JOIN metabolic_cycle c ON c.cycle_id=r.cycle_id "
                "WHERE r.cycle_id=? AND n.cycle_id=c.cycle_id "
                "AND n.kind='health_check' AND n.status='completed' "
                "AND r.stage='verify' AND r.status='passed' "
                "AND c.status='completed'",
                (cycle_id,),
            ).fetchone()
        if row is None:
            return {"status": "BLOCKED", "reason": "missing_verified_receipt"}
        receipt = row[0]
        if not permitted():
            return {"status": "BLOCKED", "reason": "authorization_changed"}
        store = AutonomousTaskStore(db)
        payload = {"scope": SCOPE, "cycle_id": cycle_id, "receipt_id": receipt}
        task = store.enqueue(
            "pulse_check",
            payload,
            idempotency_key="resident-verify:" + receipt,
            max_attempts=2,
        )
        ident = task["task_id"]
        if task["task_type"] != "pulse_check" or task["payload"] != payload:
            return {"status": "BLOCKED", "reason": "unexpected_task_contract"}
        artifacts = root / "mission-artifacts"
        artifacts.mkdir(exist_ok=True)
        artifact = artifacts / (ident + ".json")
        if task["status"] == "completed":
            sha = _evidence(artifact, ident, cycle_id, receipt)
            if sha and task["result_ref"] == str(artifact):
                return {
                    "status": "PASS",
                    "task_id": ident,
                    "artifact_sha256": sha,
                    "reused": True,
                    "scope": SCOPE,
                }
            return {"status": "BLOCKED", "reason": "completed_evidence_missing"}
        store.recover_expired()
        worker = "android-maintenance-" + uuid4().hex
        claimed = store.claim_task(ident, worker, lease_seconds=30)
        if claimed is None:
            return {"status": "BLOCKED", "reason": "mission_not_claimable"}
        generation = claimed["lease_generation"]
        if not permitted():
            deferred = store.defer_unstarted(
                ident, worker, generation, "authorization_changed", delay_seconds=0
            )
            return {
                "status": "BLOCKED",
                "reason": "authorization_changed" if deferred else "defer_denied",
            }
        if not store.start(ident, worker, generation):
            return {"status": "BLOCKED", "reason": "mission_start_denied"}
        partial = artifacts / (ident + "." + str(generation) + ".part")
        try:
            deadline = time.monotonic() + 2.0
            with sqlite3.connect(db, timeout=2) as con:
                con.set_progress_handler(
                    lambda: int(time.monotonic() >= deadline), 1000
                )
                integrity = con.execute("PRAGMA quick_check").fetchone()[0]
                fk_ok = con.execute("PRAGMA foreign_key_check").fetchone() is None
            if integrity != "ok" or not fk_ok:
                raise RuntimeError("ledger_integrity_failed")
            with partial.open("x", encoding="utf-8") as out:
                json.dump(
                    {
                        **payload,
                        "task_id": ident,
                        "sqlite": integrity,
                        "foreign_keys_ok": fk_ok,
                    },
                    out,
                    sort_keys=True,
                )
                out.flush()
                os.fsync(out.fileno())
            if not permitted():
                cancelled = store.cancel(
                    ident, worker, generation, "authorization_changed"
                )
                return {
                    "status": "BLOCKED",
                    "reason": "authorization_changed" if cancelled else "cancel_denied",
                }
            os.replace(partial, artifact)
            sha = _evidence(artifact, ident, cycle_id, receipt)
            if not sha or not store.complete(ident, worker, generation, str(artifact)):
                raise RuntimeError("completion_not_verified")
            return {
                "status": "PASS",
                "task_id": ident,
                "artifact_sha256": sha,
                "reused": False,
                "scope": SCOPE,
            }
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            store.fail(ident, worker, generation, type(exc).__name__)
            return {"status": "BLOCKED", "reason": type(exc).__name__}
        finally:
            partial.unlink(missing_ok=True)


def governed_execute(directory, cycle_id, reading, *, permit=None):
    decision = admission(reading)
    if decision["status"] != "PASS":
        return {
            "status": "BLOCKED",
            "reason": "governor:" + decision["reason"],
            "scope": SCOPE,
        }
    return execute(directory, cycle_id, permit=permit)


def governed_execute_json(directory, cycle_id, reading):
    return json.dumps(governed_execute(directory, cycle_id, json.loads(str(reading))))


def certify(cache, transport):
    with TemporaryDirectory(prefix="resident-mission-", dir=cache) as directory:
        root = Path(directory)
        result = tick(root, transport)
        assert result["status"] == "PASS"
        cycle_id = result["cycle_id"]
        assert execute(root, cycle_id + 999)["status"] == "BLOCKED"
        reading = {
            "ramMiB": 3072,
            "diskGiB": 10,
            "thermal": 0,
            "batteryPercent": 80,
            "charging": False,
            "cpuCount": 8,
            "lowMemory": False,
            "powerSave": False,
        }
        assert (
            governed_execute(root, cycle_id, {**reading, "thermal": 3})["status"]
            == "BLOCKED"
        )
        assert not (root / "mission-artifacts").exists()
        first = governed_execute(root, cycle_id, reading)
        assert first["status"] == "PASS" and not first["reused"], first
        second = execute(root, cycle_id)
        assert second["status"] == "PASS" and second["reused"], second
        assert first["task_id"] == second["task_id"]
        assert first["artifact_sha256"] == second["artifact_sha256"]
        store = AutonomousTaskStore(root / "metabolic.sqlite3")
        task = store.get(first["task_id"])
        assert task["status"] == "completed" and task["attempt"] == 1
        Path(task["result_ref"]).unlink()
        assert execute(root, cycle_id)["status"] == "BLOCKED"
        return json.dumps(
            {
                "status": "PASS",
                "scope": SCOPE,
                "idempotent": True,
                "missing_receipt_denied": True,
                "missing_artifact_denied": True,
                "full_worker_loop": False,
            }
        )
