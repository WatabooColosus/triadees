"""PV32.7: isolated experience consolidation and indexed candidate retention."""

import json
import sys
from pathlib import Path

from pv31_independent_review import digest
from pv31_integral_review import _load
from pv32_qualia_needs import interpret
from pv32_recoverable_procedure import compile_procedure

from triade.core.architecture_contract import review_experience
from triade.db import sqlite3

MAX_EVIDENCE_BYTES = 1048576
CATEGORY = "neuronal_education"
SUBCATEGORY = "output_governance"


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def fuse(curriculum, transfer, source_commit):
    qualia = interpret(curriculum, transfer, source_commit)
    procedure = compile_procedure(curriculum, transfer, source_commit)
    if procedure["status"] != "candidate_ready":
        raise ValueError("no recoverable procedure")
    observation = qualia["observation"]
    if procedure["source_review_sha256"] != observation["review_sha256"]:
        raise ValueError("experience provenance mismatch")
    refs = [
        "sha256:" + observation["curriculum_evidence_sha256"],
        "sha256:" + observation["transfer_evidence_sha256"],
        "sha256:" + procedure["procedure_sha256"],
    ]
    admission = review_experience(
        evidence=refs, verified=True, contradictions=observation["regression_ids"]
    )
    result = {
        "scope": "pv32_crystal_candidate_fusion",
        "category": CATEGORY,
        "subcategory": SUBCATEGORY,
        "capability": procedure["capability"],
        "source_commit_claimed": source_commit,
        "source_commit_authenticated": False,
        "qualia_sha256": qualia["needs_sha256"],
        "procedure": procedure,
        "evidence_refs": refs,
        "scores": observation["scores"],
        "transfer_accuracy": observation["transfer_accuracy"],
        "needs": observation["needs"],
        "regression_ids": observation["regression_ids"],
        "review_disposition": admission,
        "status": "candidate_only",
        "learning_admitted": False,
        "promotion_allowed": False,
        "execution_authorized": False,
        "stable_memory_written": False,
        "identity_updated": False,
        "production": False,
    }
    return {**result, "fusion_sha256": digest(result)}


def _path(directory):
    root = Path(directory).absolute()
    if not root.is_dir() or root.resolve() != root:
        raise ValueError("isolated candidate directory required")
    path = root / "pv32-candidates.sqlite3"
    if path.is_symlink():
        raise ValueError("candidate database symlink prohibited")
    return path


def _read(conn, key):
    row = conn.execute(
        "SELECT record, curriculum, transfer, source_commit, record_digest "
        "FROM pv32_candidates WHERE candidate_id=?",
        (key,),
    ).fetchone()
    if row is None:
        raise ValueError("candidate not found")
    record, curriculum, transfer = (json.loads(raw) for raw in row[:3])
    if digest(record) != row[4] or record["fusion_sha256"] != key:
        raise ValueError("candidate integrity mismatch")
    if record != fuse(curriculum, transfer, row[3]):
        raise ValueError("candidate provenance mismatch")
    indexed = conn.execute(
        "SELECT need FROM pv32_needs WHERE candidate_id=? ORDER BY need", (key,)
    ).fetchall()
    if [item[0] for item in indexed] != sorted(record["needs"]):
        raise ValueError("candidate needs index mismatch")
    return record, curriculum, transfer


def store(directory, curriculum, transfer, source_commit):
    evidence = [_encode(item) for item in (curriculum, transfer)]
    if any(len(raw.encode("utf-8")) > MAX_EVIDENCE_BYTES for raw in evidence):
        raise ValueError("candidate evidence exceeds budget")
    record = fuse(curriculum, transfer, source_commit)
    key = record["fusion_sha256"]
    with sqlite3.connect(_path(directory), timeout=0.25) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv32_candidates ("
            "candidate_id TEXT PRIMARY KEY, capability TEXT NOT NULL, "
            "record TEXT NOT NULL, curriculum TEXT NOT NULL, transfer TEXT NOT NULL, "
            "source_commit TEXT NOT NULL, record_digest TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS pv32_capability_idx "
            "ON pv32_candidates(capability)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv32_needs ("
            "need TEXT NOT NULL, candidate_id TEXT NOT NULL, "
            "PRIMARY KEY(need,candidate_id))"
        )
        cursor = conn.execute(
            "INSERT OR IGNORE INTO pv32_candidates VALUES(?,?,?,?,?,?,?)",
            (
                key,
                record["capability"],
                _encode(record),
                *evidence,
                source_commit,
                digest(record),
            ),
        )
        created = cursor.rowcount == 1
        if created:
            conn.executemany(
                "INSERT INTO pv32_needs VALUES(?,?)",
                [(need, key) for need in record["needs"]],
            )
        if _read(conn, key)[0] != record:
            raise ValueError("candidate storage conflict")
    return {
        "status": "candidate_stored" if created else "candidate_reused",
        "candidate_id": key,
        "learning_admitted": False,
        "promotion_allowed": False,
    }


def recover(directory, key):
    with sqlite3.connect(
        _path(directory).as_uri() + "?mode=ro", uri=True, timeout=0.25
    ) as conn:
        return _read(conn, key)


def find(directory, capability):
    with sqlite3.connect(
        _path(directory).as_uri() + "?mode=ro", uri=True, timeout=0.25
    ) as conn:
        rows = conn.execute(
            "SELECT candidate_id FROM pv32_candidates "
            "WHERE capability=? ORDER BY candidate_id LIMIT 129",
            (capability,),
        ).fetchall()
        if len(rows) > 128:
            raise ValueError("candidate retrieval exceeds budget")
        records = [_read(conn, row[0])[0] for row in rows]
        if any(record["capability"] != capability for record in records):
            raise ValueError("capability index mismatch")
        return records


if __name__ == "__main__":
    result = store(sys.argv[1], _load(sys.argv[2]), _load(sys.argv[3]), sys.argv[4])
    print(_encode(result))
