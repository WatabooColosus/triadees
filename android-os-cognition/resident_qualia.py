"""Resident Qualia observation of verified maintenance, never user conversations."""

import fcntl
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from canonical_mission_evidence import SCOPE as CANONICAL_SCOPE
from canonical_mission_evidence import verified as verify_canonical
from metabolic_continuity import tick
from mobile_governor import admission
from qualia_probe import observe
from resident_mission import SCOPE, _evidence, execute

from triade.db import sqlite3

# Keep the old flat directory readable; partition new observations by
# monotonic metabolic cycle. At most one verified maintenance task per cycle.
MAX_RECORDS = 128
DISK_RESERVE = 2 * 1024**3 + 64 * 1024**2


def observation_path(root, task_id, cycle):
    """Resolve the legacy record or its deterministic cycle segment."""
    if not re.fullmatch(r"task-[0-9a-f]{32}", task_id):
        raise ValueError("invalid task identity")
    if type(cycle) is not int or cycle <= 0:
        raise ValueError("invalid cycle")
    folder = root / "qualia-observations"
    legacy = folder / (task_id + ".sqlite3")
    segment = folder / "segments-v2" / str((cycle - 1) // MAX_RECORDS)
    current = segment / legacy.name
    for path in (folder, segment.parent, segment, legacy, current):
        if path.is_symlink():
            raise ValueError("invalid observation path")
    if legacy.exists() and current.exists():
        raise ValueError("duplicate observation identity")
    if legacy.exists():
        if not legacy.is_file():
            raise ValueError("invalid legacy observation")
        return legacy
    if current.exists() and not current.is_file():
        raise ValueError("invalid segmented observation")
    return current


def observation_read_uri(path):
    """Read a published observation under the metabolic writer lock.

    A standalone SQLite file can be opened immutable without creating WAL
    sidecars. If a legacy file has pending journal data, use ordinary
    read-only SQLite so that committed WAL frames are not ignored.
    """
    pending = False
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.is_symlink() or (sidecar.exists() and not sidecar.is_file()):
            raise ValueError("invalid observation sidecar")
        if suffix != "-shm" and sidecar.exists() and sidecar.stat().st_size:
            pending = True
    return path.as_uri() + ("?mode=ro" if pending else "?mode=ro&immutable=1")


def process(directory, mission, reading, *, permit=lambda: True, publish=None):
    if permit() is not True:
        return {"status": "PAUSED", "reason": "authorization_changed"}
    if admission(reading)["status"] != "PASS":
        return {"status": "BLOCKED", "reason": "governor_denied"}
    root = Path(directory).resolve()
    task_id = mission.get("task_id", "")
    cycle = mission.get("cycle_id")
    digest = mission.get("artifact_sha256", "")
    if (
        mission.get("status") != "PASS"
        or mission.get("scope") not in (SCOPE, CANONICAL_SCOPE)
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
        if permit() is not True:
            return {"status": "PAUSED", "reason": "authorization_changed"}
        if mission["scope"] == CANONICAL_SCOPE:
            if not verify_canonical(root, mission):
                return {"status": "BLOCKED", "reason": "mission_evidence_invalid"}
        else:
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
        try:
            target = observation_path(root, task_id, cycle)
        except ValueError:
            return {"status": "BLOCKED", "reason": "observation_path_invalid"}
        folder = target.parent
        reused = target.is_file()
        if not reused:
            if shutil.disk_usage(root).free < DISK_RESERVE:
                return {"status": "BLOCKED", "reason": "observation_disk_reserve"}
            if permit() is not True:
                return {"status": "PAUSED", "reason": "authorization_changed"}
            folder.mkdir(parents=True, exist_ok=True)
            if len(list(folder.glob("*.sqlite3"))) >= MAX_RECORDS:
                return {"status": "BLOCKED", "reason": "segment_capacity"}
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
                # Publish only a self-contained SQLite image, never a WAL
                # database whose committed contents depend on a staging file.
                with sqlite3.connect(staged) as con:
                    result = con.execute("PRAGMA journal_mode=DELETE").fetchone()
                    if result[0].lower() != "delete":
                        return {"status": "BLOCKED", "reason": "observation_journal"}
                with staged.open("rb") as src:
                    os.fsync(src.fileno())
                if permit() is not True:
                    return {"status": "PAUSED", "reason": "authorization_changed"}
                if publish is None:
                    os.replace(staged, target)
                elif publish(staged, target) is not True:
                    return {"status": "PAUSED", "reason": "publication_denied"}
        try:
            uri = observation_read_uri(target)
        except ValueError:
            return {"status": "BLOCKED", "reason": "observation_path_invalid"}
        with sqlite3.connect(uri, uri=True) as con:
            stored = con.execute(
                "SELECT report FROM mobile_observation_report WHERE digest=?",
                (digest,),
            ).fetchone()
            ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            counts = [
                con.execute(
                    f"SELECT count(*) FROM {table} WHERE run_id=?", (task_id,)
                ).fetchone()[0]
                for table in (
                    "qualia_experiences",
                    "qualia_signals",
                    "qualia_central_packets",
                    "qualia_storage_packets",
                    "qualia_states",
                )
            ]
            experience = con.execute(
                "SELECT evidence_refs_json FROM qualia_experiences WHERE run_id=?",
                (task_id,),
            ).fetchone()
            promoted = con.execute(
                "SELECT count(*) FROM qualia_storage_packets WHERE run_id=? "
                "AND promotion_status!='candidate'",
                (task_id,),
            ).fetchone()[0]
        if not stored or not ok:
            return {"status": "BLOCKED", "reason": "observation_invalid"}
        report = json.loads(stored[0])
        if (
            report.get("status") != "PASS"
            or report.get("evidence_ref") != "sha256:" + digest
            or counts != [1, 1, 1, 1, 1]
            or experience is None
            or json.loads(experience[0]) != ["sha256:" + digest]
            or promoted != 0
        ):
            return {"status": "BLOCKED", "reason": "observation_evidence_invalid"}
        if permit() is not True:
            return {"status": "PAUSED", "reason": "authorization_changed"}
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


def process_json(directory, mission, reading, host=None):
    def permit():
        return host is None or (
            host.allowed() is True and host.foregroundPending() is False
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
    with TemporaryDirectory(prefix="resident-qualia-", dir=cache) as folder:
        root = Path(folder)
        cycle = tick(root, transport)
        assert cycle["status"] == "PASS", cycle
        mission = execute(root, cycle["cycle_id"])
        assert mission["status"] == "PASS", mission
        mission["cycle_id"] = cycle["cycle_id"]
        denied = process(root, mission, {**reading, "thermal": 3})
        assert denied["status"] == "BLOCKED"
        assert not (root / "qualia-observations").exists()
        altered = {**mission, "artifact_sha256": "0" * 64}
        assert process(root, altered, reading)["status"] == "BLOCKED"
        first = process(root, mission, reading)
        assert first["status"] == "PASS" and not first["reused"], first
        second = process(root, mission, reading)
        assert second["status"] == "PASS" and second["reused"], second
        assert first["evidence_ref"] == second["evidence_ref"]
        target = observation_path(root, mission["task_id"], mission["cycle_id"])
        assert len(list(target.parent.glob("*.sqlite3"))) == 1
        with sqlite3.connect(target) as con:
            con.execute("UPDATE qualia_storage_packets SET promotion_status='stable'")
        assert process(root, mission, reading)["status"] == "BLOCKED"
        artifact = root / "mission-artifacts" / (mission["task_id"] + ".json")
        artifact.unlink()
        assert process(root, mission, reading)["status"] == "BLOCKED"
        return json.dumps(
            {
                "status": "PASS",
                "duplicate_prevented": True,
                "resource_denied": True,
                "altered_evidence_denied": True,
                "missing_artifact_denied": True,
                "promotion_denied": True,
            }
        )
