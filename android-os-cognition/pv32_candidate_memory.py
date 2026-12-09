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
MAX_RECORD_BYTES = 65536
MAX_CANDIDATES = 32
MAX_PAYLOAD_BYTES = 8 * 1024 * 1024
MAX_DATABASE_BYTES = 16 * 1024 * 1024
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
    for suffix in ("", "-wal", "-shm", "-journal"):
        target = path.with_name(path.name + suffix)
        if target.is_symlink() or (
            target.exists()
            and (not target.is_file() or target.stat().st_size > MAX_DATABASE_BYTES)
        ):
            raise ValueError("invalid candidate database file")
    return path


def _read(conn, key):
    row = conn.execute(
        "SELECT record, curriculum, transfer, source_commit, record_digest "
        "FROM pv32_candidates WHERE candidate_id=? "
        "AND length(CAST(record AS BLOB))<=? "
        "AND length(CAST(curriculum AS BLOB))<=? "
        "AND length(CAST(transfer AS BLOB))<=?",
        (key, MAX_RECORD_BYTES, MAX_EVIDENCE_BYTES, MAX_EVIDENCE_BYTES),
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


def store(directory, curriculum, transfer, source_commit, *, permitted=None):
    if permitted is not None and permitted() is not True:
        raise ValueError("candidate authority")
    evidence = [_encode(item) for item in (curriculum, transfer)]
    if any(len(raw.encode("utf-8")) > MAX_EVIDENCE_BYTES for raw in evidence):
        raise ValueError("candidate evidence exceeds budget")
    record = fuse(curriculum, transfer, source_commit)
    encoded = _encode(record)
    if len(encoded.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("candidate record exceeds budget")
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
        existing = conn.execute(
            "SELECT 1 FROM pv32_candidates WHERE candidate_id=?", (key,)
        ).fetchone()
        if existing is None:
            count, size = conn.execute(
                "SELECT count(*), coalesce(sum(length(CAST(record AS BLOB)) + "
                "length(CAST(curriculum AS BLOB)) + "
                "length(CAST(transfer AS BLOB))), 0) FROM pv32_candidates"
            ).fetchone()
            added = sum(len(raw.encode("utf-8")) for raw in (encoded, *evidence))
            if count >= MAX_CANDIDATES or size + added > MAX_PAYLOAD_BYTES:
                raise ValueError("candidate storage capacity reached")
        cursor = conn.execute(
            "INSERT OR IGNORE INTO pv32_candidates VALUES(?,?,?,?,?,?,?)",
            (
                key,
                record["capability"],
                encoded,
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
        if permitted is not None and permitted() is not True:
            raise ValueError("candidate authority changed")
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
        conn.execute("BEGIN")
        return _read(conn, key)


def find(directory, capability=None, *, need=None):
    """Exact indexed candidate lookup; no stable memory or automatic selection."""
    if capability is None and need is None:
        raise ValueError("candidate selector required")
    for selector in (capability, need):
        if selector is not None and (
            type(selector) is not str or not 1 <= len(selector) <= 128
        ):
            raise ValueError("invalid candidate selector")
    with sqlite3.connect(
        _path(directory).as_uri() + "?mode=ro", uri=True, timeout=0.25
    ) as conn:
        conn.execute("BEGIN")
        if need is None:
            rows = conn.execute(
                "SELECT candidate_id FROM pv32_candidates "
                "WHERE capability=? ORDER BY candidate_id LIMIT ?",
                (capability, MAX_CANDIDATES + 1),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT candidate_id FROM pv32_needs "
                "WHERE need=? ORDER BY candidate_id LIMIT ?",
                (need, MAX_CANDIDATES + 1),
            ).fetchall()
        if len(rows) > MAX_CANDIDATES:
            raise ValueError("candidate retrieval exceeds budget")
        records = [_read(conn, row[0])[0] for row in rows]
        if need is not None and any(need not in record["needs"] for record in records):
            raise ValueError("need index mismatch")
        if need is None and any(
            record["capability"] != capability for record in records
        ):
            raise ValueError("capability index mismatch")
        return [
            record
            for record in records
            if capability is None or record["capability"] == capability
        ]


if __name__ == "__main__":
    result = store(sys.argv[1], _load(sys.argv[2]), _load(sys.argv[3]), sys.argv[4])
    print(_encode(result))
