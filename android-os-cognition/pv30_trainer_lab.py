"""PV30.3: persistent formation contract, never a competence attestation."""

import json
from hashlib import sha256

from pv30_creator_lab import read_candidate

from triade.core.neuron_creator import NeuronSpec
from triade.core.neuron_trainer import NeuronTrainer
from triade.db import sqlite3
from triade.neurons.curriculum import operational_curriculum


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _digest(value):
    return sha256(_encode(value).encode("utf-8")).hexdigest()


def _contract(lab, candidate):
    receipt = lab.read(candidate["proposal_task_id"])
    curriculum = operational_curriculum("response_echo")
    if receipt["proposal"]["curriculum"] != curriculum:
        raise ValueError("curriculum evidence changed")
    assessment = NeuronTrainer().evaluate(NeuronSpec(**candidate["spec"])).to_dict()
    if assessment["status"] not in {"candidate", "experimental_candidate"}:
        raise ValueError("specification requires refinement")
    return {
        "scope": "pv30_formation_contract",
        "candidate_id": candidate["candidate_id"],
        "candidate_sha256": _digest(candidate),
        "status": "awaiting_education",
        "assessment_kind": "specification_review",
        "assessment": assessment,
        "objective": curriculum["objective"],
        "curriculum_sha256": curriculum["sha256"],
        "held_out_case_ids": curriculum["held_out_case_ids"],
        "phases": ["baseline", "assisted", "unassisted_repeat"],
        "minimum_accuracy": curriculum["minimum_held_out_accuracy"],
        "regressions_max": curriculum["regressions_max"],
        "independent_verification_required": True,
        "competence_certified": False,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
    }


def read_formation(lab):
    candidate = read_candidate(lab)
    with sqlite3.connect(lab.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        row = conn.execute(
            "SELECT record_json,record_sha256 FROM pv30_formation_contracts "
            "WHERE candidate_id=?",
            (candidate["candidate_id"],),
        ).fetchone()
    expected = _contract(lab, candidate)
    if row != (_encode(expected), _digest(expected)):
        raise ValueError("formation contract unavailable or inconsistent")
    return expected


def prepare_formation(lab):
    if not lab._allowed():
        return {"status": "deferred", "execution_authorized": False}
    candidate = read_candidate(lab)
    record = _contract(lab, candidate)
    encoded = _encode(record)
    if len(encoded.encode("utf-8")) > 65536:
        raise ValueError("formation exceeds storage budget")
    if not lab._allowed():
        return {"status": "deferred", "execution_authorized": False}
    with sqlite3.connect(lab.db, timeout=0.25) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv30_formation_contracts ("
            "candidate_id TEXT PRIMARY KEY, record_json TEXT NOT NULL, "
            "record_sha256 TEXT NOT NULL)"
        )
        if not lab._allowed():
            return {"status": "deferred", "execution_authorized": False}
        cursor = conn.execute(
            "INSERT OR IGNORE INTO pv30_formation_contracts VALUES(?,?,?)",
            (candidate["candidate_id"], encoded, _digest(record)),
        )
        created = cursor.rowcount == 1
        row = conn.execute(
            "SELECT record_json,record_sha256 FROM pv30_formation_contracts "
            "WHERE candidate_id=?",
            (candidate["candidate_id"],),
        ).fetchone()
        if row != (encoded, _digest(record)):
            raise ValueError("formation contract conflict")
    verified = read_formation(lab)
    return {
        "status": "formation_created" if created else "formation_reused",
        "formation": verified,
        "execution_authorized": False,
    }
