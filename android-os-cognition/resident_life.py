"""Bounded original LifePulse observation over a private Qualia evidence copy."""

import fcntl
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from life_observation_probe import MobileObservationPulse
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


def process(directory, mission, reading):
    qualia = observe_qualia(directory, mission, reading)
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
        source = root / "qualia-observations" / (task_id + ".sqlite3")
        folder = root / "life-observations"
        folder.mkdir(exist_ok=True)
        target = folder / (task_id + ".json")
        if target.exists():
            if target.stat().st_size > 16384:
                return {"status": "BLOCKED", "reason": "report_size"}
            report = json.loads(target.read_text(encoding="utf-8"))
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
            ):
                return {"status": "BLOCKED", "reason": "report_invalid"}
            return {**report, "reused": True}
        with TemporaryDirectory(prefix="staging-", dir=folder) as tmp:
            scratch = Path(tmp)
            db = scratch / "life.sqlite3"
            with (
                sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src,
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
            os.replace(staged, target)
        return {**report, "reused": False}


def process_json(directory, mission, reading):
    return json.dumps(
        process(directory, json.loads(str(mission)), json.loads(str(reading)))
    )
