"""Consolidate evidence references in the existing isolated candidate Bodega."""

import json
import re

from pv31_independent_review import digest
from pv32_candidate_memory import _path, _read, recover
from pv33_activity_gate import assess
from pv35_resident_formation import compare

from triade.db import sqlite3

MAX_LINK_BYTES = 16384
MAX_LINKS = 32


def _build(directory, candidates, host, candidate_id):
    record, curriculum, transfer = recover(candidates, candidate_id)
    diagnostic = compare(
        directory,
        candidates,
        host,
        curriculum,
        transfer,
        record["source_commit_claimed"],
    )
    if (
        diagnostic["status"] != "diagnostic_ready"
        or diagnostic["candidate_id"] != candidate_id
        or record["review_disposition"] != "candidate_for_governed_review"
        or diagnostic["learning_admitted"] is not False
        or diagnostic["winner_selected"] is not False
    ):
        raise ValueError("candidate review incomplete")
    body = {
        "scope": "pv35_crystal_resident_candidate",
        "candidate_id": candidate_id,
        "capability": record["capability"],
        "evidence_refs": record["evidence_refs"],
        "qualia_sha256": record["qualia_sha256"],
        "creator_review_sha256": diagnostic["creator_review_sha256"],
        "formation_sha256": diagnostic["formation_sha256"],
        "prospective_manifest_sha256": diagnostic["prospective_protocol"][
            "manifest_sha256"
        ],
        "retrospective_total": diagnostic["total"],
        "historical_model_correct": diagnostic["historical_model_correct"],
        "symbolic_correct": diagnostic["symbolic_correct"],
        "status": "candidate_only",
        "learning_admitted": False,
        "promotion_allowed": False,
        "execution_authorized": False,
        "stable_memory_written": False,
        "identity_updated": False,
        "production": False,
        "model_calls": 0,
    }
    return {**body, "crystal_sha256": digest(body)}


def _ready(host):
    return assess(host, "symbolic")["status"] == "REVIEW_READY"


def _key(candidate_id):
    return type(candidate_id) is str and re.fullmatch(r"[0-9a-f]{64}", candidate_id)


def consolidate(directory, candidates, host, candidate_id):
    if not _key(candidate_id) or not _ready(host):
        raise ValueError("crystal identity or authority")
    # Existing evidence is mandatory. Do not create a second candidate or DB.
    record = _build(directory, candidates, host, candidate_id)
    encoded = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)
    if len(encoded.encode("utf-8")) > MAX_LINK_BYTES:
        raise ValueError("crystal link exceeds budget")
    with sqlite3.connect(_path(candidates), timeout=0.25) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if _read(conn, candidate_id)[0]["evidence_refs"] != record["evidence_refs"]:
            raise ValueError("source candidate changed")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv35_crystal_links ("
            "candidate_id TEXT PRIMARY KEY, record TEXT NOT NULL, digest TEXT NOT NULL)"
        )
        existing = conn.execute(
            "SELECT record,digest FROM pv35_crystal_links WHERE candidate_id=?",
            (candidate_id,),
        ).fetchone()
        created = existing is None
        if created:
            count = conn.execute("SELECT count(*) FROM pv35_crystal_links").fetchone()[
                0
            ]
            if count >= MAX_LINKS:
                raise ValueError("crystal capacity")
            conn.execute(
                "INSERT INTO pv35_crystal_links VALUES(?,?,?)",
                (candidate_id, encoded, digest(record)),
            )
        elif existing != (encoded, digest(record)):
            raise ValueError("crystal link conflict")
        if not _ready(host):
            raise ValueError("authority changed")
    return {
        "status": "candidate_linked" if created else "candidate_reused",
        "candidate_id": candidate_id,
        "crystal_sha256": record["crystal_sha256"],
        "formation_sha256": record["formation_sha256"],
        "learning_admitted": False,
        "promotion_allowed": False,
        "stable_memory_written": False,
    }


def restore(directory, candidates, host, candidate_id):
    if not _key(candidate_id) or not _ready(host):
        raise ValueError("crystal identity or authority")
    expected = _build(directory, candidates, host, candidate_id)
    with sqlite3.connect(
        _path(candidates).as_uri() + "?mode=ro", uri=True, timeout=0.25
    ) as conn:
        conn.execute("BEGIN")
        row = conn.execute(
            "SELECT record,digest FROM pv35_crystal_links WHERE candidate_id=? "
            "AND length(CAST(record AS BLOB))<=?",
            (candidate_id, MAX_LINK_BYTES),
        ).fetchone()
        if row is None:
            raise ValueError("crystal link missing")
        record = json.loads(row[0])
        if digest(record) != row[1] or record != expected:
            raise ValueError("crystal provenance mismatch")
        if _read(conn, candidate_id)[0]["evidence_refs"] != record["evidence_refs"]:
            raise ValueError("source candidate changed")
        if not _ready(host):
            raise ValueError("authority changed")
        return record
