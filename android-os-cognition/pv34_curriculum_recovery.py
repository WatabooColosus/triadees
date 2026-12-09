"""Explicit candidate retry review, not a native permit or automatic replay."""

import json

from pv31_independent_review import digest
from pv31_native_curriculum import (
    STEPS,
    _contract,
    _intent,
    _path,
    _prepare,
    turn_lease,
)

from triade.db import sqlite3

ACKNOWLEDGMENT = "retry_uncertain_measurement_once"


def resolve(directory, host, expected_intent, acknowledgment):
    base = {
        "scope": "pv34_curriculum_recovery",
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "production": False,
        "prior_execution_known": False,
    }

    def permitted():
        return (
            host.allowed() is True
            and host.foregroundPending() is False
            and host.recoveryAllowed() is True
        )

    def denied(reason):
        return {**base, "status": "BLOCKED", "reason": reason}

    if acknowledgment != ACKNOWLEDGMENT:
        return denied("explicit_acknowledgment_required")
    try:
        if not permitted():
            return denied("recovery_authority")
        if not _path(directory).is_file():
            return denied("curriculum_missing")
        with (
            turn_lease(directory),
            sqlite3.connect(_path(directory), timeout=0.25) as conn,
        ):
            contract = _contract()
            index = len(_prepare(conn, contract))
            pending = conn.execute(
                "SELECT idx,digest FROM curriculum_intent WHERE singleton=1"
            ).fetchone()
            if (
                index >= len(STEPS)
                or pending is None
                or pending != (index, _intent(index, contract))
                or pending[1] != expected_intent
            ):
                return denied("intent_mismatch")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS curriculum_recovery "
                "(idx INTEGER PRIMARY KEY, intent TEXT NOT NULL, receipt TEXT NOT NULL)"
            )
            if conn.execute(
                "SELECT 1 FROM curriculum_recovery WHERE idx=?", (index,)
            ).fetchone():
                return denied("retry_budget_exhausted")
            if not permitted():
                return denied("recovery_authority")
            record = {
                **base,
                "status": "RETRY_REVIEWED",
                "completed": index,
                "intent_sha256": expected_intent,
                "acknowledgment": ACKNOWLEDGMENT,
                "metabolic_reservation_required": True,
            }
            receipt = {**record, "receipt_sha256": digest(record)}
            conn.execute(
                "INSERT INTO curriculum_recovery VALUES(?,?,?)",
                (index, expected_intent, json.dumps(receipt, sort_keys=True)),
            )
            conn.execute("DELETE FROM curriculum_intent WHERE singleton=1")
            if not permitted():
                conn.rollback()
                return denied("recovery_authority_changed")
            return receipt
    except Exception:  # noqa: BLE001 - no recovery when authority or storage is uncertain
        return denied("lease_or_storage_unavailable")
