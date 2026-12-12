"""Archive certified procedural evidence as a quarantined Bodega candidate."""

import json
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_resident_rule_transfer import run

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.crystal import Crystal
from triade.qualia.bus import QualiaBus
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience
from triade.qualia.store import QualiaStore

SCOPE = "isolated_procedural_candidate_review_v1"
RULE_SHA = "aa7e6da0099c131069bbcecd48205f7c24eb54db32794e3473b5593bfd78c295"
MAX_BYTES = 8388608


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return sha256(stream.read(MAX_BYTES + 1)).hexdigest()


def candidate(report):
    if (
        report["status"] != "PASS"
        or report["scope"] != "frozen_rule_compositional_transfer"
        or report["rule_sha256"] != RULE_SHA
        or report["scores"]["revised"]["correct"] != 11
        or report["scores"]["revised"]["false_accepts"] != 3
        or report["scores"]["guarded"]["correct"] != 14
        or report["guarded_score_is_not_independent_learning"] is not True
        or report["promotion_allowed"] is not False
        or report["model_calls"] != 0
    ):
        raise ValueError("unexpected certified transfer")
    return {
        "rule": report["revised_rule"],
        "rule_sha256": RULE_SHA,
        "source_sha256": digest(report),
        "limitations": report["unseen_fault_families"],
        "false_accepts": 3,
        "transfer_total": 14,
        "promotion_allowed": False,
        "execution_authorized": False,
    }


def fields(report):
    body = candidate(report)
    return {
        "run_id": "f1-procedural-" + body["source_sha256"][:24],
        "neuron_type": "formation_observation",
        "source_type": "runtime",
        "source": "ci:49004591443",
        "mission": "Revisar una regla procedimental experimental.",
        "observation": "Once de catorce aciertos; tres falsos positivos.",
        "extracted_pattern": "La verificación canónica no demuestra aprendizaje.",
        "proposed_learning": json.dumps(body, sort_keys=True),
        "confidence": 0.7,
        "usefulness": 0.6,
        "evidence_refs": [
            "sha256:" + body["source_sha256"],
            "sha256:" + RULE_SHA,
        ],
    }


def inspect(db, report):
    expected = fields(report)
    with closing(sqlite3.connect(db)) as con:
        ids = con.execute("SELECT packet_id FROM experience_packet_archive").fetchall()
        if (
            len(ids) != 1
            or con.execute("PRAGMA quick_check").fetchall() != [("ok",)]
            or con.execute("PRAGMA foreign_key_check").fetchone() is not None
            or con.execute("SELECT count(*) FROM semantic_documents").fetchone()[0]
        ):
            raise ValueError("archive integrity")
    packet = ContinuityEngine(db).restore_packet(ids[0][0])
    storage = packet.metadata["storage_packet"]
    central = packet.metadata["central_packet"]
    bodega = Bodega(db)
    rows = QualiaStore(db).list_storage_packets(packet.run_id, limit=2)
    experiences = bodega.list_qualia_experiences(packet.run_id, limit=2)
    crystals = bodega.list_recent_crystals(limit=2)
    memory = bodega.recall(InputPacket("regla procedimental auditoría metabólica"))
    if (
        packet.run_id != expected["run_id"]
        or any(packet.experience.get(k) != v for k, v in expected.items())
        or central["status"] != "hypothesis"
        or central["validation_need"] != "verify_before_use"
        or storage["promotion_status"] != "candidate"
        or storage["verification_status"] != "unverified"
        or len(rows) != 1
        or any(rows[0].get(k) != v for k, v in storage.items())
        or sha256(storage["content"].encode()).hexdigest() != storage["content_hash"]
        or len(experiences) != 1
        or experiences[0]["id"] != packet.experience["id"]
        or experiences[0]["evidence_refs"] != expected["evidence_refs"]
        or len(crystals) != 1
        or crystals[0]["run_id"] != packet.run_id
        or crystals[0]["q_crystal"] != Crystal().regulate_from_packet(packet).q_crystal
        or memory.semantic_matches
        or memory.episodic_matches
    ):
        raise ValueError("candidate mismatch")
    return {
        "packet_id": packet.id,
        "storage_id": storage["id"],
        "source_sha256": digest(report),
        "rule_sha256": RULE_SHA,
    }


def archive(root, report):
    if report != json.loads(json.dumps(run())):
        raise ValueError("independent replay differs from source")
    root.mkdir()
    target = root / "candidate.sqlite3"
    with TemporaryDirectory(dir=root) as tmp:
        db = Path(tmp) / "staged.sqlite3"
        bus = QualiaBus(db, allow_learning=False, archive_packets=True)
        packet = bus.publish_qualia_packet(
            NeuronExperience(**fields(report)), ingest_learning=False
        )
        bodega = Bodega(db)
        bodega.create_run(
            InputPacket(
                "Regla formativa aislada",
                source="education_lab",
                run_id=packet.run_id,
            )
        )
        bodega.store_crystal(Crystal().regulate_from_packet(packet))
        anchor = inspect(db, report)
        with closing(sqlite3.connect(db)) as con:
            assert con.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        if db.stat().st_size > MAX_BYTES:
            raise ValueError("archive size")
        with db.open("rb") as stream:
            os.fsync(stream.fileno())
        os.link(db, target)
    anchor["archive_sha256"] = file_sha(target)
    (root / "anchor.json").write_text(json.dumps(anchor, sort_keys=True))
    return anchor


def recover(root, report, anchor, *, scope, permitted):
    blocked = {
        "status": "BLOCKED",
        "promotion_allowed": False,
        "execution_authorized": False,
        "production": False,
    }
    if scope != SCOPE or permitted is not True:
        return blocked
    target = root / "candidate.sqlite3"
    try:
        body = candidate(report)
        if (
            root.is_symlink()
            or target.is_symlink()
            or not target.is_file()
            or target.stat().st_size > MAX_BYTES
            or file_sha(target) != anchor["archive_sha256"]
            or body["source_sha256"] != anchor["source_sha256"]
            or any(
                target.with_name(target.name + suffix).exists()
                for suffix in ("-wal", "-shm", "-journal")
            )
        ):
            return blocked
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "review.sqlite3"
            shutil.copyfile(target, db)
            if file_sha(db) != anchor["archive_sha256"]:
                return blocked
            restored = inspect(db, report)
            if restored != {
                key: value for key, value in anchor.items() if key != "archive_sha256"
            }:
                return blocked
        if file_sha(target) != anchor["archive_sha256"]:
            return blocked
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        return blocked
    return {
        **blocked,
        "status": "CANDIDATE_REVIEW",
        "candidate": body,
        "storage_id": anchor["storage_id"],
        "packet_id": anchor["packet_id"],
        "ordinary_recall_excluded": True,
        "crystal_reopened": True,
        "weights_updated": False,
        "learning_demonstrated": False,
    }


def exercise(root, report):
    anchor = json.loads((root / "anchor.json").read_text())
    args = {"scope": SCOPE, "permitted": True}
    result = recover(root, report, anchor, **args)
    assert result["status"] == "CANDIDATE_REVIEW", result
    assert result["candidate"]["false_accepts"] == 3
    assert result["candidate"]["limitations"] == report["unseen_fault_families"]
    assert "candidate" not in recover(
        root, report, anchor, scope=SCOPE, permitted=False
    )
    assert "candidate" not in recover(
        root, report, anchor, scope="ordinary_chat", permitted=True
    )
    changed = {**report, "revised_rule": ["tarea_terminada"]}
    assert "candidate" not in recover(root, changed, anchor, **args)
    with TemporaryDirectory() as tmp:
        other = Path(tmp) / "tampered"
        shutil.copytree(root, other)
        db = other / "candidate.sqlite3"
        with closing(sqlite3.connect(db)) as con:
            con.execute("UPDATE semantic_documents SET content='altered'")
            con.execute("PRAGMA user_version=123")
            con.commit()
        assert "candidate" not in recover(other, report, anchor, **args)
    assert file_sha(root / "candidate.sqlite3") == anchor["archive_sha256"]
    return {
        "status": "PASS",
        "scope": SCOPE,
        "recovered": result,
        "source_unchanged": True,
        "denials": 4,
        "production": False,
        "promotion_allowed": False,
    }


if __name__ == "__main__":
    action, root, source = sys.argv[1:]
    source = Path(source)
    if source.stat().st_size > 1048576:
        raise ValueError("source size")
    report = json.loads(source.read_text())
    result = (
        archive(Path(root), report)
        if action == "archive"
        else exercise(Path(root), report)
    )
    print(json.dumps(result, sort_keys=True))
