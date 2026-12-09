"""Bounded resident observation. Native host owns admission and publication."""

import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from mobile_governor import admission
from pv28_worker_device_probe import step
from pv29_metabolic_coordination import review
from resident_qualia import DISK_RESERVE, observation_path
from resident_qualia import process as verify_qualia


def process(directory, mission, reading, host):
    def permitted():
        return host.allowed() is True and host.foregroundPending() is False

    def fresh():
        try:
            current = json.loads(str(host.readResources()))
            age = current.get("ageMillis")
            return (
                type(age) is int
                and 0 <= age <= 5000
                and admission(current)["status"] == "PASS"
                and permitted()
            )
        except (TypeError, ValueError, AttributeError):
            return False

    base = {
        "scope": "resident_worker_observation_only",
        "model_calls": 0,
        "personal_memory_connected": False,
        "learning_admitted": False,
        "full_worker_loop": False,
    }

    def paused(reason):
        return {**base, "status": "PAUSED", "reason": reason}

    if not permitted():
        return paused("authority")
    if admission(reading)["status"] != "PASS" or not fresh():
        return paused("resources")
    root = Path(directory).resolve()
    shared = review(
        root / "runner-rest.json",
        json.loads(str(host.readResources())),
        permitted=permitted(),
        foreground_pending=host.foregroundPending(),
    )
    if shared["status"] in ("PAUSED", "BLOCKED"):
        return paused("shared_metabolism:" + shared["reason"])
    # Missing ledger preserves existing model-free maintenance, never inference.
    # Revalidate the maintenance evidence and its existing Qualia observation.
    task_id, cycle = mission.get("task_id"), mission.get("cycle_id")
    try:
        source = observation_path(root, task_id, cycle)
    except (TypeError, ValueError):
        return paused("invalid_mission")
    if not source.is_file():
        return paused("qualia_required")
    verified = verify_qualia(
        root, mission, reading, permit=permitted, publish=lambda *_: False
    )
    if verified["status"] != "PASS" or not verified["reused"]:
        return paused("qualia_unverified")
    folder = root / "worker-observations" / "segments-v2" / str((cycle - 1) // 128)
    target = folder / (task_id + ".json")
    if any(
        p.is_symlink() for p in (folder.parent.parent, folder.parent, folder, target)
    ):
        return paused("invalid_path")
    expected = {
        **base,
        "status": "PASS",
        "task_id": task_id,
        "cycle_id": cycle,
        "evidence_ref": verified["evidence_ref"],
        "worker_pulse": 1,
    }
    if target.exists():
        try:
            valid = (
                target.is_file()
                and target.stat().st_size <= 4096
                and json.loads(target.read_text(encoding="utf-8")) == expected
            )
        except (OSError, ValueError):
            valid = False
        if not valid:
            return paused("invalid_receipt")
        return {**expected, "reused": True} if fresh() else paused("authority")
    if not permitted() or root.stat().st_dev != source.stat().st_dev:
        return paused("authority_or_storage")
    if shutil.disk_usage(root).free < DISK_RESERVE:
        return paused("disk_reserve")
    folder.mkdir(parents=True, exist_ok=True)
    if len(list(folder.glob("*.json"))) >= 128:
        return paused("segment_capacity")
    with TemporaryDirectory(prefix="staging-", dir=folder) as scratch:
        result = json.loads(step(scratch, host, "pulse-1"))
        if result["status"] != "observed" or result["cycle"] != 1:
            return paused("worker_not_verified")
        staged = Path(scratch) / "report.json"
        with staged.open("x", encoding="utf-8") as out:
            json.dump(expected, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        shared = review(
            root / "runner-rest.json",
            json.loads(str(host.readResources())),
            permitted=permitted(),
            foreground_pending=host.foregroundPending(),
        )
        if shared["status"] in ("PAUSED", "BLOCKED"):
            return paused("shared_metabolism:" + shared["reason"])
        if not fresh() or host.publishObservation(str(staged), str(target)) is not True:
            return paused("publication_denied")
    return {**expected, "reused": False} if fresh() else paused("authority")


def process_json(directory, mission, reading, host):
    return json.dumps(
        process(directory, json.loads(str(mission)), json.loads(str(reading)), host)
    )
