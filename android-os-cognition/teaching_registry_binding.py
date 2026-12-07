"""Read-only registry binding for synthetic teaching observations."""

import hmac
import json
from pathlib import Path

from teaching_qualia_gate import route_receipt
from teaching_receipt import digest, verify

from triade.db import sqlite3


def inspect_binding(
    root: Path, *, receipt_sha: str, candidate_id: int, candidate_name: str
) -> dict:
    """Read an isolated lab database and construct an evidence manifest."""
    receipt = verify(
        root / "receipt.json", expected_sha=receipt_sha, candidate_id=candidate_id
    )
    lesson = json.loads((root / "lesson.json").read_text(encoding="utf-8"))
    if digest(lesson) != receipt["lesson_sha256"]:
        raise ValueError("lesson mismatch")
    db = (root / "formation.sqlite3").resolve()
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as con:
        con.execute("BEGIN")
        row = con.execute(
            "SELECT name,status,contract_json FROM neurons WHERE id=?",
            (candidate_id,),
        ).fetchone()
        training = con.execute(
            "SELECT training_data,score,status FROM neuron_training WHERE neuron_id=?",
            (candidate_id,),
        ).fetchall()
    if (
        row is None
        or row[0] != candidate_name
        or row[1] not in {"candidate", "experimental_candidate"}
        or len(training) != 1
    ):
        raise ValueError("candidate registry mismatch")
    assessment = json.loads(training[0][0])
    if (
        assessment["name"] != candidate_name
        or assessment["status"] != row[1]
        or training[0][2] != row[1]
        or assessment["score"] != training[0][1]
    ):
        raise ValueError("formative assessment mismatch")
    return {
        "scope": "isolated_synthetic_registry_binding_v1",
        "candidate_id": candidate_id,
        "candidate_name": candidate_name,
        "candidate_status": row[1],
        "contract_sha256": digest(json.loads(row[2])),
        "assessment_sha256": digest(assessment),
        "receipt_sha256": receipt_sha,
        "lesson_sha256": receipt["lesson_sha256"],
        "corpus_sha256": receipt["corpus_sha256"],
        "model_sha256": receipt["model_sha256"],
    }


def route_bound(
    root: Path,
    *,
    receipt_sha: str,
    candidate_id: int,
    candidate_name: str,
    expected_binding_sha: str,
) -> dict:
    """Require a separately retained manifest digest; not native attestation."""
    binding = inspect_binding(
        root,
        receipt_sha=receipt_sha,
        candidate_id=candidate_id,
        candidate_name=candidate_name,
    )
    if not hmac.compare_digest(digest(binding), expected_binding_sha):
        raise ValueError("registry binding mismatch")
    result = route_receipt(
        root / "receipt.json", expected_sha=receipt_sha, candidate_id=candidate_id
    )
    result["registry_binding_sha256"] = expected_binding_sha
    result["native_provenance_verified"] = False
    result["competence_certified"] = False
    result["persisted"] = False
    return result
