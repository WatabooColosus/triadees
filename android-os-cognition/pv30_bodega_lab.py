"""PV30.7: isolate and index candidate experiences without stable memory writes."""

import json
from hashlib import sha256

from pv30_creator_lab import read_candidate
from pv30_crystal_lab import fuse_experiences
from worker_education_consolidation import read_candidate as read_cohort_record

from triade.db import sqlite3

CATEGORY = "neuronal_education"
SUBCATEGORY = "output_governance"
MAX_BYTES = 65536


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _digest(value):
    return sha256(_encode(value).encode("utf-8")).hexdigest()


def _check_fusion(fusion):
    body = dict(fusion)
    digest = body.pop("fusion_sha256")
    if (
        _digest(body) != digest
        or body["status"] != "candidate_fused"
        or body["bodega_admission"] != "candidate_only"
        or body["packet_count"] != 24
        or body["learning_admitted"] is not False
        or body["stable_memory_written"] is not False
        or body["promotion_allowed"] is not False
    ):
        raise ValueError("Bodega candidate admission denied")


def _read(conn, candidate_id):
    row = conn.execute(
        "SELECT record_json,record_sha256 FROM pv30_bodega_candidates "
        "WHERE candidate_id=?",
        (candidate_id,),
    ).fetchone()
    if row is None:
        raise ValueError("Bodega candidate missing")
    record = json.loads(row[0])
    if (
        _digest(record) != row[1]
        or record["candidate_id"] != candidate_id
        or record["category"] != CATEGORY
        or record["subcategory"] != SUBCATEGORY
        or record["status"] != "candidate_only"
        or record["learning_admitted"] is not False
    ):
        raise ValueError("Bodega candidate integrity mismatch")
    _check_fusion(record["fusion"])
    indexed = conn.execute(
        "SELECT need FROM pv30_bodega_needs WHERE candidate_id=? ORDER BY need",
        (candidate_id,),
    ).fetchall()
    if [item[0] for item in indexed] != sorted(record["fusion"]["needs"]):
        raise ValueError("Bodega index integrity mismatch")
    return record


def read_memory(lab):
    """Read the candidate and check its original persisted source identity."""
    candidate = read_candidate(lab)
    with sqlite3.connect(lab.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        record = _read(conn, candidate["candidate_id"])
    source = read_cohort_record(lab.db, candidate["proposal_task_id"])
    if (
        record["proposal_task_id"] != candidate["proposal_task_id"]
        or record["fusion"]["cohort_record_sha256"] != _digest(source)
        or record["fusion"]["candidate_id"] != candidate["candidate_id"]
    ):
        raise ValueError("Bodega source identity mismatch")
    return record


def find_need(lab, need):
    """Exact indexed lookup; never return unvalidated or stable knowledge."""
    if not isinstance(need, str) or not 1 <= len(need) <= 100:
        raise ValueError("invalid need")
    record = read_memory(lab)
    with sqlite3.connect(lab.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        row = conn.execute(
            "SELECT candidate_id FROM pv30_bodega_needs "
            "WHERE need=? AND candidate_id=?",
            (need, record["candidate_id"]),
        ).fetchone()
    return [record] if row is not None else []


def store_experience(educator):
    lab = educator.plan
    fusion = fuse_experiences(educator)
    if fusion["status"] != "candidate_fused":
        return {"status": fusion["status"], "learning_admitted": False}
    _check_fusion(fusion)
    candidate = read_candidate(lab)
    record = {
        "category": CATEGORY,
        "subcategory": SUBCATEGORY,
        "status": "candidate_only",
        "candidate_id": candidate["candidate_id"],
        "proposal_task_id": candidate["proposal_task_id"],
        "fusion": fusion,
        "learning_admitted": False,
    }
    encoded = _encode(record)
    if len(encoded.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Bodega candidate exceeds storage budget")
    if not lab._allowed() or educator.probe._check() is not None:
        return {"status": "deferred", "learning_admitted": False}
    with sqlite3.connect(lab.db, timeout=0.25) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv30_bodega_candidates ("
            "candidate_id TEXT PRIMARY KEY, record_json TEXT NOT NULL, "
            "record_sha256 TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv30_bodega_needs ("
            "need TEXT NOT NULL, candidate_id TEXT NOT NULL, "
            "PRIMARY KEY(need,candidate_id))"
        )
        if not lab._allowed() or educator.probe._check() is not None:
            return {"status": "deferred", "learning_admitted": False}
        cursor = conn.execute(
            "INSERT OR IGNORE INTO pv30_bodega_candidates VALUES(?,?,?)",
            (candidate["candidate_id"], encoded, _digest(record)),
        )
        created = cursor.rowcount == 1
        if created:
            conn.executemany(
                "INSERT INTO pv30_bodega_needs VALUES(?,?)",
                [(need, candidate["candidate_id"]) for need in fusion["needs"]],
            )
        if _read(conn, candidate["candidate_id"]) != record:
            raise ValueError("Bodega candidate conflict")
    return {
        "status": "candidate_stored" if created else "candidate_reused",
        "memory": read_memory(lab),
        "learning_admitted": False,
    }
