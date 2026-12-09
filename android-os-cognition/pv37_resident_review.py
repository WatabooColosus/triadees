"""Reconstruct the fixed cohorts from durable captures, with no new inference."""

import json

from pv31_independent_review import digest
from pv31_integral_review import review
from pv31_native_curriculum import (
    MAX_RECEIPT_BYTES,
    STEPS,
    _contract,
    _encode,
    _path,
    _read,
)
from pv31_transfer_evaluation import CASES, manifest
from pv33_activity_gate import assess

from triade.db import sqlite3


def _records(conn, table, count):
    if table not in ("pv37_curriculum_native", "pv37_transfer_receipts"):
        raise ValueError("invalid evidence table")
    rows = conn.execute(
        "SELECT idx,CASE WHEN length(CAST(record AS BLOB))<=? THEN record END,"
        f"digest FROM {table} ORDER BY idx LIMIT ?",
        (MAX_RECEIPT_BYTES, count + 1),
    ).fetchall()
    if len(rows) != count:
        raise ValueError("missing or excess captured evidence")
    result = []
    for index, (idx, raw, checksum) in enumerate(rows):
        if idx != index or raw is None:
            raise ValueError("capture index or budget")
        record = json.loads(raw)
        if digest(record) != checksum:
            raise ValueError("capture integrity")
        result.append(record)
    return result


def reconstruct(directory, host, source_commit):
    if assess(host, "symbolic")["status"] != "REVIEW_READY":
        raise ValueError("review authority")
    path = _path(directory)
    with sqlite3.connect(
        path.as_uri() + "?mode=ro", uri=True, timeout=0.25
    ) as conn:
        conn.execute("BEGIN")
        contract = _contract()
        if conn.execute("SELECT record FROM curriculum_contract").fetchone() != (
            _encode(contract),
        ):
            raise ValueError("curriculum contract")
        receipts = _read(conn)
        if (
            len(receipts) != len(STEPS)
            or conn.execute("SELECT idx FROM curriculum_intent").fetchone() is not None
            or conn.execute("SELECT idx FROM pv37_transfer_intent").fetchone() is not None
            or conn.execute("SELECT digest FROM pv37_transfer_contract").fetchone()
            != (digest([digest(receipts), manifest()["manifest_sha256"]]),)
        ):
            raise ValueError("incomplete or uncertain evidence")
        calls = _records(conn, "pv37_curriculum_native", len(STEPS))
        transfers = _records(conn, "pv37_transfer_receipts", len(CASES))
    curriculum = {
        **contract,
        "status": "COMPLETE",
        "completed": len(STEPS),
        "receipts": receipts,
        "receipts_sha256": digest(receipts),
        "native_calls": calls,
        "scope_released": True,
        "physical_device_verified": False,
    }
    transfer = {
        "scope": "pv31_native_transfer_instrumentation",
        "completed": len(CASES),
        "records": transfers,
        "scope_released": True,
        "physical_device_verified": False,
        "production": False,
        "learning_admitted": False,
    }
    result = review(curriculum, transfer, source_commit)
    if assess(host, "symbolic")["status"] != "REVIEW_READY":
        raise ValueError("review authority changed")
    return {
        "scope": "pv37_resident_reconstruction",
        "curriculum": curriculum,
        "transfer": transfer,
        "review": result,
        "model_calls": 0,
        "scope_release_claim_from_host_contract": True,
        "native_attestation_independent": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
    }
