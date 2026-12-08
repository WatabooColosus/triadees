"""Bounded original LifePulse observation over a private Qualia evidence copy."""

import fcntl
import hashlib
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from life_observation_probe import MobileObservationPulse
from metabolic_continuity import tick
from resident_mission import execute
from resident_qualia import DISK_RESERVE, observation_path, observation_read_uri
from resident_qualia import process as observe_qualia

from triade.db import sqlite3


def _protected(db):
    with sqlite3.connect(db) as con:
        return [
            con.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
            for table in (
                "identity_core",
                "auto_identity",
                "neurons",
                "semantic_documents",
                "qualia_experiences",
                "qualia_storage_packets",
            )
        ]


def process(directory, mission, reading, *, permit=lambda: True, publish=None):
    if permit() is not True:
        return {"status": "PAUSED", "reason": "authorization_changed"}
    qualia = observe_qualia(
        directory, mission, reading, permit=permit, publish=publish
    )
    if qualia["status"] == "PAUSED":
        return qualia
    if qualia["status"] != "PASS":
        return {"status": "BLOCKED", "reason": "qualia_not_verified"}
    root = Path(directory).resolve()
    task_id = qualia["task_id"]
    ref = qualia["evidence_ref"]
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "BUSY", "reason": "metabolic_ledger_busy"}
        if permit() is not True:
            return {"status": "PAUSED", "reason": "authorization_changed"}
        try:
            source = observation_path(root, task_id, qualia["cycle_id"])
        except ValueError:
            return {"status": "BLOCKED", "reason": "observation_path_invalid"}
        if not source.is_file():
            return {"status": "BLOCKED", "reason": "observation_missing"}
        try:
            source_uri = observation_read_uri(source)
        except ValueError:
            return {"status": "BLOCKED", "reason": "observation_path_invalid"}
        legacy = root / "life-observations" / (task_id + ".json")
        folder = legacy.parent
        if source.parent != root / "qualia-observations":
            folder = folder / "segments-v2" / source.parent.name
        target = folder / legacy.name
        for path in (legacy.parent, folder.parent, folder, legacy, target):
            if path.is_symlink():
                return {"status": "BLOCKED", "reason": "report_path_invalid"}
        if target != legacy and legacy.exists():
            if target.exists():
                return {"status": "BLOCKED", "reason": "duplicate_report"}
            target = legacy
            folder = legacy.parent
        if target.exists():
            if target.stat().st_size > 16384:
                return {"status": "BLOCKED", "reason": "report_size"}
            try:
                report = json.loads(target.read_text(encoding="utf-8"))
            except (ValueError, UnicodeError):
                return {"status": "BLOCKED", "reason": "report_invalid"}
            if not isinstance(report, dict):
                return {"status": "BLOCKED", "reason": "report_invalid"}
            if (
                report.get("status") != "PASS"
                or report.get("scope") != "resident_life_observation_only"
                or report.get("task_id") != task_id
                or report.get("evidence_ref") != ref
                or report.get("cycle_id") != qualia["cycle_id"]
                or report.get("protected_tables_unchanged") is not True
                or report.get("continuous_runner") is not False
                or report.get("observed_conversation_runs") != 0
                or report.get("qualia_experiences") != 1
                or report.get("reflection_checks") != 1
                or report.get("stable_promotion") is not False
                or report.get("production_memory_connected") is not False
                or report.get("runner_doctor_connected") is not False
                or report.get("qualia_questions") != qualia["introspection_questions"]
            ):
                return {"status": "BLOCKED", "reason": "report_invalid"}
            if permit() is not True:
                return {"status": "PAUSED", "reason": "authorization_changed"}
            return {**report, "reused": True}
        if shutil.disk_usage(root).free < DISK_RESERVE:
            return {"status": "BLOCKED", "reason": "observation_disk_reserve"}
        if permit() is not True:
            return {"status": "PAUSED", "reason": "authorization_changed"}
        folder.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="staging-", dir=folder) as tmp:
            scratch = Path(tmp)
            db = scratch / "life.sqlite3"
            with (
                sqlite3.connect(source_uri, uri=True) as src,
                sqlite3.connect(db) as dest,
            ):
                src.backup(dest)
            before = _protected(db)
            pulse = MobileObservationPulse(
                db_path=db,
                runs_dir=scratch / "runs",
                interval_seconds=60,
                reflection_limit=10,
                continuous_run_enabled=False,
                autonomy_level="observe_only",
            )
            result = pulse.tick()
            with sqlite3.connect(db) as con:
                experience = con.execute(
                    "SELECT evidence_refs_json FROM qualia_experiences WHERE run_id=?",
                    (task_id,),
                ).fetchall()
            if (
                result["status"] != "ok"
                or result["integrity"]["ok"] is not True
                or result["integrity"]["observed_runs"] != 0
                or result["counters"]["reflection_checks"] != 1
                or result["continuous_runner"]["enabled"] is not False
                or result["continuous_runner"]["cycles"] != 0
                or before != _protected(db)
                or len(experience) != 1
                or json.loads(experience[0][0]) != [ref]
            ):
                return {"status": "BLOCKED", "reason": "life_observation_unverified"}
            report = {
                "status": "PASS",
                "scope": "resident_life_observation_only",
                "task_id": task_id,
                "cycle_id": qualia["cycle_id"],
                "evidence_ref": ref,
                "qualia_experiences": 1,
                "qualia_questions": qualia["introspection_questions"],
                "reflection_checks": 1,
                "reflection_observations": result["reflection"]["observations"],
                "reflection_scope": "original_analyzer_no_conversation_runs",
                "observed_conversation_runs": 0,
                "protected_tables_unchanged": True,
                "continuous_runner": False,
                "runner_doctor_connected": False,
                "production_memory_connected": False,
                "stable_promotion": False,
            }
            staged = scratch / "report.json"
            with staged.open("x", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, sort_keys=True)
                out.flush()
                os.fsync(out.fileno())
            if permit() is not True:
                return {"status": "PAUSED", "reason": "authorization_changed"}
            if publish is None:
                os.replace(staged, target)
            elif publish(staged, target) is not True:
                return {"status": "PAUSED", "reason": "publication_denied"}
        if permit() is not True:
            return {"status": "PAUSED", "reason": "authorization_changed"}
        return {**report, "reused": False}


def process_json(directory, mission, reading, host=None):
    def permit():
        return (
            host is None
            or (host.allowed() is True and host.foregroundPending() is False)
        )

    def publish(staged, target):
        return host.publishObservation(str(staged), str(target)) is True

    return json.dumps(
        process(
            directory,
            json.loads(str(mission)),
            json.loads(str(reading)),
            permit=permit,
            publish=publish if host is not None else None,
        )
    )


def certify(cache, transport):
    reading = {
        "ramMiB": 3072,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
    }
    with TemporaryDirectory(prefix="resident-life-", dir=cache) as folder:
        root = Path(folder)
        cycle = tick(root, transport)
        assert cycle["status"] == "PASS", cycle
        mission = execute(root, cycle["cycle_id"])
        assert mission["status"] == "PASS", mission
        mission["cycle_id"] = cycle["cycle_id"]
        assert process(root, mission, {**reading, "thermal": 3})["status"] == "BLOCKED"
        assert not (root / "life-observations").exists()
        observation = observe_qualia(root, mission, reading)
        assert observation["status"] == "PASS", observation
        task_id = mission["task_id"]
        source = observation_path(root, task_id, mission["cycle_id"])
        original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        first = process(root, mission, reading)
        assert first["status"] == "PASS" and not first["reused"], first
        second = process(root, mission, reading)
        assert second == {**first, "reused": True}
        assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash
        target = (
            root
            / "life-observations"
            / "segments-v2"
            / source.parent.name
            / (task_id + ".json")
        )
        assert len(list(target.parent.glob("*.json"))) == 1
        report = json.loads(target.read_text(encoding="utf-8"))
        target.write_text(
            json.dumps({**report, "continuous_runner": True}), encoding="utf-8"
        )
        assert process(root, mission, reading)["status"] == "BLOCKED"
        target.write_text(json.dumps(report), encoding="utf-8")
        artifact = root / "mission-artifacts" / (task_id + ".json")
        artifact.unlink()
        assert process(root, mission, reading)["status"] == "BLOCKED"
        return json.dumps(
            {
                "status": "PASS",
                "duplicate_prevented": True,
                "source_unchanged": True,
                "resource_denied": True,
                "invalid_report_denied": True,
                "missing_artifact_denied": True,
                "continuous_runner": False,
            }
        )
