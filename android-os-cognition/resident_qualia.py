"""Resident Qualia observation of verified maintenance, never user conversations."""

import fcntl
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from mobile_governor import admission
from qualia_probe import observe
from resident_mission import SCOPE, _evidence

from triade.db import sqlite3
from triade.qualia.store import QualiaStore

MAX_RECORDS = 128


def process(directory, mission, reading):
    if admission(reading)["status"] != "PASS":
        return {"status": "BLOCKED", "reason": "governor_denied"}
    root = Path(directory).resolve()
    task_id = mission.get("task_id", "")
    cycle = mission.get("cycle_id")
    digest = mission.get("artifact_sha256", "")
    if (
        mission.get("status") != "PASS"
        or mission.get("scope") != SCOPE
        or not re.fullmatch(r"task-[0-9a-f]{32}", task_id)
        or type(cycle) is not int
        or cycle <= 0
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):
        return {"status": "BLOCKED", "reason": "invalid_mission"}
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "BUSY", "reason": "metabolic_ledger_busy"}
        db = root / "metabolic.sqlite3"
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=2) as con:
            row = con.execute(
                "SELECT payload_json,result_ref FROM autonomous_tasks "
                "WHERE task_id=? AND task_type='pulse_check' AND status='completed'",
                (task_id,),
            ).fetchone()
            if row is None:
                return {"status": "BLOCKED", "reason": "missing_completed_task"}
            payload = json.loads(row[0])
            receipt = payload.get("receipt_id")
            valid = con.execute(
                "SELECT 1 FROM metabolic_receipts r "
                "JOIN metabolic_needs n ON n.need_id=r.need_id "
                "JOIN metabolic_cycle c ON c.cycle_id=r.cycle_id "
                "WHERE r.receipt_id=? AND r.cycle_id=? AND n.cycle_id=c.cycle_id "
                "AND n.kind='health_check' AND n.status='completed' "
                "AND r.stage='verify' AND r.status='passed' AND c.status='completed'",
                (receipt, cycle),
            ).fetchone()
        artifact = root / "mission-artifacts" / (task_id + ".json")
        if (
            payload.get("scope") != SCOPE
            or payload.get("cycle_id") != cycle
            or not valid
            or row[1] != str(artifact)
            or _evidence(artifact, task_id, cycle, receipt) != digest
        ):
            return {"status": "BLOCKED", "reason": "mission_evidence_invalid"}
        folder = root / "qualia-observations"
        folder.mkdir(exist_ok=True)
        target = folder / (task_id + ".sqlite3")
        reused = target.is_file()
        if not reused:
            if len(list(folder.glob("*.sqlite3"))) >= MAX_RECORDS:
                return {"status": "BLOCKED", "reason": "observation_capacity"}
            with TemporaryDirectory(prefix="staging-", dir=folder) as tmp:
                staged = Path(tmp) / "observation.sqlite3"
                report = observe(staged, mission)
                with sqlite3.connect(staged) as con:
                    con.execute(
                        "CREATE TABLE mobile_observation_report "
                        "(digest TEXT PRIMARY KEY, report TEXT NOT NULL)"
                    )
                    con.execute(
                        "INSERT INTO mobile_observation_report VALUES (?,?)",
                        (digest, json.dumps(report, ensure_ascii=False)),
                    )
                with staged.open("rb") as src:
                    os.fsync(src.fileno())
                os.replace(staged, target)
        with sqlite3.connect(target.as_uri() + "?mode=ro", uri=True) as con:
            stored = con.execute(
                "SELECT report FROM mobile_observation_report WHERE digest=?",
                (digest,),
            ).fetchone()
            ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        if not stored or not ok:
            return {"status": "BLOCKED", "reason": "observation_invalid"}
        report = json.loads(stored[0])
        store = QualiaStore(target)
        counts = store.counts(task_id)
        if (
            report.get("status") != "PASS"
            or report.get("evidence_ref") != "sha256:" + digest
            or not all(n == 1 for n in counts.values())
            or store.list_experiences(task_id)[0]["evidence_refs"]
            != ["sha256:" + digest]
        ):
            return {"status": "BLOCKED", "reason": "observation_evidence_invalid"}
        return {
            "status": "PASS",
            "scope": "resident_qualia_observation_only",
            "task_id": task_id,
            "cycle_id": cycle,
            "evidence_ref": report["evidence_ref"],
            "persisted_components": 5,
            "introspection_questions": report["introspection_questions"],
            "reused": reused,
            "learning_ingested": False,
            "full_life_pulse": False,
        }


def process_json(directory, mission, reading):
    return json.dumps(
        process(directory, json.loads(str(mission)), json.loads(str(reading)))
    )
