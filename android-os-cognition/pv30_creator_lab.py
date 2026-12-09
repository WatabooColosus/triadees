"""PV30.2: persistent, evidence-bound candidate creation in the host laboratory."""

import json
from hashlib import sha256

from pv30_mission_lab import direct_next

from triade.db import sqlite3

CAPABILITY = "output_governance:response_echo"
MAX_BYTES = 65536


def _encode(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def _decode(row):
    if row is None or _digest(row[0]) != row[1]:
        raise ValueError("candidate record unavailable or inconsistent")
    record = json.loads(row[0])
    if (
        record["scope"] != "pv30_creator_candidate"
        or record["capability"] != CAPABILITY
        or record["candidate_id"] != _digest(CAPABILITY)
        or record["status"] != "awaiting_formation"
        or record["execution_authorized"] is not False
        or record["learning_admitted"] is not False
        or record["promotion_allowed"] is not False
    ):
        raise ValueError("invalid candidate contract")
    return record


def _validate_anchor(lab, record):
    receipt = lab.read(record["proposal_task_id"])
    if (
        _digest(_encode(receipt)) != record["receipt_sha256"]
        or lab._evidence(record["source_run_id"]) != receipt["source"]
        or receipt["source"]["evidence_ref"] != record["evidence_ref"]
        or receipt["proposal"]["candidate"]["creator_spec"] != record["spec"]
    ):
        raise ValueError("candidate evidence changed")


def read_candidate(lab):
    """Recover a candidate and revalidate its original Central receipt."""
    with sqlite3.connect(lab.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        row = conn.execute(
            "SELECT record_json,record_sha256 FROM pv30_creator_candidates "
            "WHERE capability=?",
            (CAPABILITY,),
        ).fetchone()
    record = _decode(row)
    _validate_anchor(lab, record)
    return record


def create_candidate(lab, run_ids):
    """Create at most one inactive definition per supported capability."""
    mission = direct_next(lab, run_ids)
    if mission["status"] != "candidate_ready":
        return {"status": mission["status"], "execution_authorized": False}
    if mission["candidate_route"][2] == "reuse_capability":
        return {
            "status": "existing_definition_requires_formation_review",
            "execution_authorized": False,
        }
    receipt = lab.read(mission["proposal_task_id"])
    candidate = receipt["proposal"]["candidate"]
    spec = candidate["creator_spec"]
    if (
        _digest(_encode(receipt)) != mission["receipt_sha256"]
        or candidate["activation"] != "not_activated"
        or candidate["execution_authorized"] is not False
        or candidate["learning_admitted"] is not False
        or spec["created_by"] != "neuron_creator"
        or spec["domain"] != "output_governance"
        or spec["triggers"] != ["response_echo"]
        or spec["inputs_allowed"] != ["operational_metadata"]
        or spec["outputs_allowed"] != ["diagnostic_proposal"]
        or not {"bypass_safety", "self_approve", "write_stable_memory"}
        <= set(spec["forbidden_actions"])
    ):
        raise ValueError("invalid creator specification")
    record = {
        "scope": "pv30_creator_candidate",
        "capability": CAPABILITY,
        "candidate_id": _digest(CAPABILITY),
        "status": "awaiting_formation",
        "proposal_task_id": mission["proposal_task_id"],
        "source_run_id": mission["source_run_id"],
        "evidence_ref": mission["evidence_ref"],
        "receipt_sha256": mission["receipt_sha256"],
        "spec": spec,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
    }
    encoded = _encode(record)
    if len(encoded.encode("utf-8")) > MAX_BYTES:
        raise ValueError("candidate exceeds storage budget")
    _validate_anchor(lab, record)
    if not lab._allowed():
        return {"status": "deferred", "execution_authorized": False}
    with sqlite3.connect(lab.db, timeout=0.25) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv30_creator_candidates ("
            "capability TEXT PRIMARY KEY, record_json TEXT NOT NULL, "
            "record_sha256 TEXT NOT NULL)"
        )
        if not lab._allowed():
            return {"status": "deferred", "execution_authorized": False}
        cursor = conn.execute(
            "INSERT OR IGNORE INTO pv30_creator_candidates VALUES(?,?,?)",
            (CAPABILITY, encoded, _digest(encoded)),
        )
        created = cursor.rowcount == 1
        row = conn.execute(
            "SELECT record_json,record_sha256 FROM pv30_creator_candidates "
            "WHERE capability=?",
            (CAPABILITY,),
        ).fetchone()
        stored = _decode(row)
        if stored["spec"] != spec:
            raise ValueError("candidate definition conflict")
    _validate_anchor(lab, stored)
    return {
        "status": "candidate_created" if created else "candidate_reused",
        "candidate": stored,
        "execution_authorized": False,
    }
