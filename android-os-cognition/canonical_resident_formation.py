"""One quarantined formation candidate from a verified resident experience."""

import fcntl
import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from canonical_mission_evidence import verified
from canonical_resident_maintenance import SCOPE, admitted
from resident_life import process as observe_life
from resident_qualia import DISK_RESERVE, observation_path

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.core.neuron_trainer import NeuronTrainer
from triade.runtime.task_artifacts import CanonicalTaskArtifacts

NAME = "neurona_integridad_metabolica_residente"


def specification(origin):
    spec = NeuronCreator().create(
        name=NAME,
        mission="Auditar integridad del registro metabólico de forma repetible.",
        domain="maintenance",
        rules=["Solo observar y proponer verificación."],
        triggers=["verified_canonical_qualia_life"],
        inputs_allowed=["canonical_mission_evidence"],
        outputs_allowed=["verification_proposal"],
        success_metrics=["verified_receipt", "no_duplicate_mission"],
        evidence_required=["receipt_id", "manifest_sha256", "qualia_sha256"],
        risk_level="low",
        resource_profile={"model_calls": 0},
        training_requirements={"independent_evaluation_required": True},
    )
    spec.status = "candidate"
    assessment = NeuronTrainer().evaluate(spec)
    recommendation = assessment.status
    if recommendation not in ("candidate", "experimental_candidate"):
        raise ValueError("structural_assessment_rejected")
    assessment.status = "candidate"
    assessment.required_human_review = True
    contract = {
        "scope": "resident_formation_candidate_v1",
        "specification": spec.to_dict(),
        "origin": origin,
        "activation_policy": {
            "execution_allowed": False,
            "independent_evaluation_required": True,
            "human_review_required": True,
        },
    }
    return spec, assessment, recommendation, contract


def inspect(path, contract, assessment):
    """Inspect immutable published data without a registry initializer."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8388608:
        return None
    for suffix in ("-wal", "-shm", "-journal"):
        if path.with_name(path.name + suffix).exists():
            return None
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as con:
        if con.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            return None
        if con.execute("PRAGMA foreign_key_check").fetchone() is not None:
            return None
        rows = con.execute(
            "SELECT id,name,status,contract_json FROM neurons"
        ).fetchall()
        if len(rows) != 1:
            return None
        ident, name, status, raw = rows[0]
        if name != NAME or status != "candidate" or json.loads(raw) != contract:
            return None
        rows = con.execute(
            "SELECT neuron_id,status,score,training_data FROM neuron_training"
        ).fetchall()
        if len(rows) != 1:
            return None
        if rows[0][:3] != (ident, "candidate", assessment.score):
            return None
        if json.loads(rows[0][3]) != assessment.to_dict():
            return None
        if con.execute("SELECT count(*) FROM semantic_documents").fetchone()[0]:
            return None
        return ident


def form(directory, mission, host, *, recover_only=False):
    base = {
        "status": "BLOCKED",
        "scope": "resident_formation_candidate_v1",
        "activated": False,
        "learning_demonstrated": False,
        "production": False,
        "model_calls": 0,
    }
    if not admitted(host):
        return {**base, "reason": "authority"}
    root = Path(directory).resolve()
    if root.name != "resident-metabolism-v1":
        return {**base, "reason": "root"}
    candidate_path = root / "formation-observations" / "candidate-v1.sqlite3"
    if recover_only and not candidate_path.is_file():
        return {**base, "reason": "candidate_missing"}
    try:
        reading = json.loads(str(host.readResources()))
        # Formation requires already published Qualia and Pulse, never creates
        # missing observations or publishes them through a fallback path.
        pulse = observe_life(
            root,
            mission,
            reading,
            permit=lambda: admitted(host),
            publish=lambda *_: False,
        )
        if (
            pulse.get("status") != "PASS"
            or pulse.get("reused") is not True
            or pulse.get("stable_promotion") is not False
            or pulse.get("protected_tables_unchanged") is not True
            or pulse.get("reflection_checks") != 1
        ):
            return {**base, "reason": "verified_pulse_required"}
        with (root / "metabolic.lock").open("ab") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {**base, "reason": "ledger_busy"}
            if not admitted(host) or not verified(root, mission):
                return {**base, "reason": "mission_unverified"}
            task_id = mission["task_id"]
            cycle = mission["cycle_id"]
            evidence = "sha256:" + mission["artifact_sha256"]
            if (
                pulse["task_id"] != task_id
                or pulse["cycle_id"] != cycle
                or pulse["evidence_ref"] != evidence
            ):
                return {**base, "reason": "cross_mission"}
            source = observation_path(root, task_id, cycle)
            origin = {
                "task_id": task_id,
                "cycle_id": cycle,
                "central_run_id": mission["central_run_id"],
                "receipt_id": mission["receipt_id"],
                "manifest_sha256": mission["artifact_sha256"],
                "qualia_sha256": CanonicalTaskArtifacts.sha256(source),
                "pulse_reflection_checks": pulse["reflection_checks"],
            }
            spec, assessment, recommendation, contract = specification(origin)
            folder = root / "formation-observations"
            target = folder / "candidate-v1.sqlite3"
            if folder.is_symlink() or target.is_symlink():
                return {**base, "reason": "path"}
            reused = target.exists()
            if recover_only and not reused:
                return {**base, "reason": "candidate_missing"}
            if not reused:
                if shutil.disk_usage(root).free < DISK_RESERVE or not admitted(host):
                    return {**base, "reason": "resources_or_authority"}
                folder.mkdir(exist_ok=True)
                with TemporaryDirectory(prefix="staging-", dir=folder) as tmp:
                    staged = Path(tmp) / "observation.sqlite3"
                    registry = NeuronRegistry(db_path=staged)
                    ident = registry.create_if_missing(spec, contract)
                    registry.store_training(ident, assessment)
                    with closing(sqlite3.connect(staged)) as con:
                        mode = con.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
                        if mode != "delete":
                            return {**base, "reason": "journal"}
                    if inspect(staged, contract, assessment) != ident:
                        return {**base, "reason": "staged_candidate_invalid"}
                    with staged.open("rb") as stream:
                        os.fsync(stream.fileno())
                    if not admitted(host) or not verified(root, mission):
                        return {**base, "reason": "authority_or_evidence_changed"}
                    if host.publishObservation(str(staged), str(target)) is not True:
                        return {**base, "reason": "publication_denied"}
            ident = inspect(target, contract, assessment)
            if ident is None or not admitted(host):
                return {**base, "reason": "candidate_conflict_or_authority"}
            return {
                **base,
                "status": "PASS",
                "candidate_id": ident,
                "candidate_status": "candidate",
                "structural_score": assessment.score,
                "trainer_recommendation": recommendation,
                "human_review_required": True,
                "origin": origin,
                "candidate_sha256": CanonicalTaskArtifacts.sha256(target),
                "reused": reused,
            }
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        return {**base, "reason": "formation_invalid"}


def origin_mission(directory, host):
    """Find the historical origin, without accepting a caller-supplied mission."""
    if not admitted(host):
        return None
    root = Path(directory).resolve()
    folder = root / "formation-observations"
    path = folder / "candidate-v1.sqlite3"
    if root.name != "resident-metabolism-v1" or not path.is_file():
        return None
    try:
        with (root / "metabolic.lock").open("ab") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            if not admitted(host) or folder.is_symlink() or path.is_symlink():
                return None
            if path.stat().st_size > 8388608:
                return None
            for suffix in ("-wal", "-shm", "-journal"):
                if path.with_name(path.name + suffix).exists():
                    return None
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
            ) as con:
                rows = con.execute("SELECT contract_json FROM neurons").fetchall()
            if len(rows) != 1:
                return None
            origin = json.loads(rows[0][0])["origin"]
            _, assessment, _, contract = specification(origin)
            if inspect(path, contract, assessment) is None:
                return None
            mission = {
                "status": "PASS",
                "scope": SCOPE,
                "mission_verified": True,
                "task_id": origin["task_id"],
                "cycle_id": origin["cycle_id"],
                "receipt_id": origin["receipt_id"],
                "central_run_id": origin["central_run_id"],
                "artifact_sha256": origin["manifest_sha256"],
            }
            if admitted(host) and verified(root, mission):
                return mission
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        return None
    return None


def form_json(directory, mission, host):
    return json.dumps(form(directory, json.loads(str(mission)), host), sort_keys=True)
