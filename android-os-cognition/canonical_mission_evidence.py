"""Read-only canonical mission evidence verification for resident observers."""

import json
import re
import sqlite3
from contextlib import closing

from canonical_resident_maintenance import SCOPE

from triade.runtime.task_artifacts import (
    REQUIRED_JSON,
    REQUIRED_LOGS,
    CanonicalTaskArtifacts,
)
from triade.runtime.task_leases import AutonomousTaskStore


def verified(root, mission):
    """Caller owns metabolic.lock. Never initialize or recover a queue here."""
    try:
        ident = mission["task_id"]
        cycle = mission["cycle_id"]
        digest = mission["artifact_sha256"]
        if (
            mission["status"] != "PASS"
            or mission["scope"] != SCOPE
            or mission["mission_verified"] is not True
            or not re.fullmatch(r"task-[0-9a-f]{32}", ident)
            or type(cycle) is not int
            or cycle <= 0
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            return False
        queue = root / "canonical-maintenance-v1"
        db = queue / "queue.db"
        ledger = root / "metabolic.sqlite3"
        if any(
            path.is_symlink() or path.resolve() != path
            for path in (queue, db, ledger, queue / "tasks")
        ):
            return False
        if not db.is_file() or not ledger.is_file():
            return False
        with closing(
            sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as con:
            con.row_factory = sqlite3.Row
            row = con.execute(
                "SELECT * FROM autonomous_tasks WHERE task_id=? "
                "AND task_type='pulse_check' AND status='completed'",
                (ident,),
            ).fetchone()
        if row is None:
            return False
        task = dict(row)
        payload = json.loads(task["payload_json"])
        receipt = mission["receipt_id"]
        central = mission["central_run_id"]
        if (
            not isinstance(receipt, str)
            or not receipt
            or not isinstance(central, str)
            or not central.startswith("run-")
            or payload
            != {
                "scope": SCOPE,
                "cycle_id": cycle,
                "receipt_id": receipt,
                "central_run_id": central,
            }
            or task["payload_hash"] != AutonomousTaskStore.payload_hash(payload)
            or task["idempotency_key"] != "canonical-resident:" + receipt
            or not task["worker_id"]
            or type(task["attempt"]) is not int
            or not 1 <= task["attempt"] <= 2
            or type(task["lease_generation"]) is not int
            or task["lease_generation"] < 1
        ):
            return False
        with closing(
            sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as con:
            receipts = con.execute(
                "SELECT r.receipt_id FROM metabolic_receipts r "
                "JOIN metabolic_needs n ON n.need_id=r.need_id "
                "JOIN metabolic_cycle c ON c.cycle_id=r.cycle_id "
                "WHERE r.receipt_id=? AND r.cycle_id=? AND n.cycle_id=c.cycle_id "
                "AND n.kind='health_check' AND n.status='completed' "
                "AND r.stage='verify' AND r.status='passed' AND c.status='completed'",
                (receipt, cycle),
            ).fetchall()
        if receipts != [(receipt,)]:
            return False
        bundle = CanonicalTaskArtifacts(queue, ident, attempt=task["attempt"])
        folder = bundle.path
        result = folder / "result.json"
        names = {*REQUIRED_JSON, *REQUIRED_LOGS, "manifest.json"}
        if (
            folder.is_symlink()
            or folder.resolve() != folder
            or not folder.is_dir()
            or {path.name for path in folder.iterdir()} != names
            or task["result_ref"] != str(result)
        ):
            return False
        for name in names:
            path = folder / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1048576:
                return False
        bundle.verify_completion(
            folder, task, task["worker_id"], task["lease_generation"]
        )
        return (
            bundle.sha256(folder / "manifest.json") == digest
            and json.loads(result.read_text())
            == {
                **payload,
                "task_id": ident,
                "status": "completed",
                "quick_check": "ok",
                "foreign_keys_ok": True,
            }
        )
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
