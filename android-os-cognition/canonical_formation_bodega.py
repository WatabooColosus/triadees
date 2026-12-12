"""Quarantined Bodega candidate archive; no ordinary recall or model training."""

import fcntl
import json
import os
import shutil
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from canonical_mission_evidence import verified
from canonical_resident_formation import form, origin_mission
from canonical_resident_maintenance import admitted
from resident_qualia import DISK_RESERVE

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.crystal import Crystal
from triade.qualia.bus import QualiaBus
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience
from triade.qualia.store import QualiaStore
from triade.runtime.task_artifacts import CanonicalTaskArtifacts

SCOPE = "resident_formation_candidate_review_v1"
LESSON = (
    "Una verificación requiere que el recibo corresponda a la misión, "
    "que el paquete de evidencias sea íntegro y que el resultado sea comprobable."
)


def experience_fields(candidate):
    origin = candidate["origin"]
    return {
        "run_id": origin["task_id"],
        "neuron_type": "formation_observation",
        "source_type": "runtime",
        "source": "resident_formation:" + candidate["candidate_sha256"],
        "mission": "Evaluar una candidata de auditoría metabólica.",
        "observation": "Creadora y Formadora registraron una candidata estructural.",
        "extracted_pattern": "La evaluación estructural no demuestra aprendizaje.",
        "proposed_learning": LESSON,
        "confidence": 0.7,
        "usefulness": 0.6,
        "evidence_refs": [
            "sha256:" + origin["manifest_sha256"],
            "sha256:" + candidate["candidate_sha256"],
            "sha256:" + origin["qualia_sha256"],
        ],
    }


def _inspect(db, candidate):
    """Run original Bodega readers on a private copy, not the published image."""
    fields = experience_fields(candidate)
    run = fields["run_id"]
    with closing(sqlite3.connect(db)) as con:
        ids = con.execute("SELECT packet_id FROM experience_packet_archive").fetchall()
        if len(ids) != 1:
            raise ValueError("archive_count")
        if con.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("archive_integrity")
        if con.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("archive_foreign_keys")
        if con.execute("SELECT count(*) FROM semantic_documents").fetchone()[0]:
            raise ValueError("semantic_memory_not_empty")
    packet = ContinuityEngine(db).restore_packet(ids[0][0])
    if packet.run_id != run:
        raise ValueError("run_mismatch")
    if any(packet.experience.get(k) != v for k, v in fields.items()):
        raise ValueError("experience_mismatch")
    central = packet.metadata["central_packet"]
    storage = packet.metadata["storage_packet"]
    bodega = Bodega(db)
    rows = QualiaStore(db).list_storage_packets(run, limit=2)
    experiences = bodega.list_qualia_experiences(run, limit=2)
    crystals = bodega.list_recent_crystals(limit=2)
    crystal = Crystal().regulate_from_packet(packet)
    memory = bodega.recall(InputPacket("recibo misión evidencia auditoría"))
    if (
        central["status"] != "hypothesis"
        or central["validation_need"] != "verify_before_use"
        or storage["promotion_status"] != "candidate"
        or storage["verification_status"] != "unverified"
        or len(rows) != 1
        or any(rows[0].get(k) != v for k, v in storage.items())
        or sha256(storage["content"].encode()).hexdigest() != storage["content_hash"]
        or LESSON not in storage["content"]
        or len(experiences) != 1
        or experiences[0]["id"] != packet.experience["id"]
        or experiences[0]["evidence_refs"] != fields["evidence_refs"]
        or len(crystals) != 1
        or crystals[0]["run_id"] != run
        or crystals[0]["q_crystal"] != crystal.q_crystal
        or memory.semantic_matches
        or memory.episodic_matches
    ):
        raise ValueError("candidate_integrity")
    return {
        "packet_id": packet.id,
        "storage_id": storage["id"],
        "origin": candidate["origin"],
        "candidate_sha256": candidate["candidate_sha256"],
        "ordinary_recall_excluded": True,
        "crystal_reopened": True,
    }


def archive(directory, mission, host, *, scope=SCOPE, recover_only=False):
    base = {
        "status": "BLOCKED",
        "scope": SCOPE,
        "promotion_allowed": False,
        "semantic_influence_allowed": False,
        "learning_demonstrated": False,
        "execution_authorized": False,
        "production": False,
    }
    if scope != SCOPE or not admitted(host):
        return {**base, "reason": "scope_or_authority"}
    root = Path(directory).resolve()
    candidate_path = root / "formation-observations" / "candidate-v1.sqlite3"
    if not candidate_path.is_file() or candidate_path.is_symlink():
        return {**base, "reason": "formation_required"}
    try:
        candidate = form(root, mission, host, recover_only=True)
        if (
            candidate.get("status") != "PASS"
            or candidate.get("reused") is not True
            or candidate.get("candidate_status") != "candidate"
            or candidate.get("activated") is not False
        ):
            return {**base, "reason": "formation_unverified"}
        with (root / "metabolic.lock").open("ab") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {**base, "reason": "ledger_busy"}
            if not admitted(host) or not verified(root, mission):
                return {**base, "reason": "source_unverified"}
            folder = root / "formation-bodega"
            target = folder / "candidate-v1.sqlite3"
            if folder.is_symlink() or target.is_symlink():
                return {**base, "reason": "archive_path"}
            reused = target.exists()
            if recover_only and not reused:
                return {**base, "reason": "archive_missing"}
            if shutil.disk_usage(root).free < DISK_RESERVE:
                return {**base, "reason": "disk_reserve"}
            folder.mkdir(exist_ok=True)
            with TemporaryDirectory(prefix="staging-", dir=folder) as tmp:
                db = Path(tmp) / "observation.sqlite3"
                if reused:
                    if not target.is_file() or target.stat().st_size > 8388608:
                        return {**base, "reason": "archive_size"}
                    for suffix in ("-wal", "-shm", "-journal"):
                        if target.with_name(target.name + suffix).exists():
                            return {**base, "reason": "archive_sidecar"}
                    shutil.copyfile(target, db)
                else:
                    fields = experience_fields(candidate)
                    bus = QualiaBus(db, allow_learning=False, archive_packets=True)
                    packet = bus.publish_qualia_packet(
                        NeuronExperience(**fields), ingest_learning=False
                    )
                    bodega = Bodega(db)
                    bodega.create_run(
                        InputPacket(
                            "Evaluación formativa residente",
                            source="resident_formation",
                            run_id=packet.run_id,
                        )
                    )
                    bodega.store_crystal(Crystal().regulate_from_packet(packet))
                report = _inspect(db, candidate)
                if not admitted(host) or not verified(root, mission):
                    return {**base, "reason": "authority_or_evidence_changed"}
                if not reused:
                    with closing(sqlite3.connect(db)) as con:
                        mode = con.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
                        if mode != "delete":
                            return {**base, "reason": "archive_journal"}
                    with db.open("rb") as stream:
                        os.fsync(stream.fileno())
                    if not admitted(host):
                        return {**base, "reason": "authority"}
                    if host.publishObservation(str(db), str(target)) is not True:
                        return {**base, "reason": "publication_denied"}
                if not admitted(host):
                    return {**base, "reason": "authority"}
                return {
                    **base,
                    **report,
                    "status": "PASS",
                    "reused": reused,
                    "archive_sha256": CanonicalTaskArtifacts.sha256(target),
                    "requires_independent_evaluation": True,
                }
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        return {**base, "reason": "archive_invalid"}


def recover(directory, mission, host, *, scope):
    result = archive(directory, mission, host, scope=scope, recover_only=True)
    if result["status"] != "PASS":
        return result
    return {**result, "status": "CANDIDATE_REVIEW", "lesson": LESSON}


def archive_json(directory, mission, host):
    return json.dumps(
        archive(directory, json.loads(str(mission)), host), sort_keys=True
    )


def recover_json(directory, mission, host, scope):
    result = recover(directory, json.loads(str(mission)), host, scope=str(scope))
    return json.dumps(result, sort_keys=True)


def recover_origin(directory, host, *, scope):
    """Recover only the verified original candidate, even after a later pulse."""
    if scope == SCOPE:
        mission = origin_mission(directory, host)
        if mission is not None:
            return recover(directory, mission, host, scope=scope)
    return {
        "status": "BLOCKED",
        "scope": SCOPE,
        "reason": "origin_or_scope_unverified",
        "promotion_allowed": False,
        "semantic_influence_allowed": False,
        "learning_demonstrated": False,
        "execution_authorized": False,
        "production": False,
    }


def archive_origin_json(directory, host):
    """Resume only the original candidate archive; never emit the lesson."""
    mission = origin_mission(directory, host)
    if mission is None:
        result = {"status": "BLOCKED", "reason": "origin_unverified"}
    else:
        result = archive(directory, mission, host)
        if result["status"] == "PASS":
            result["historical_origin"] = True
    return json.dumps(result, sort_keys=True)
