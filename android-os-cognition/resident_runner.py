"""One canonical rules-only Runner cycle under the existing Android supervisor."""

import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from mobile_governor import admission
from resident_worker import process as verify_worker

from triade.core.runner import TriadeRunner
from triade.core.runner_isolated_recovery import recover_isolated_cycle


def process(directory, mission, reading, host):
    base = {
        "scope": "resident_canonical_runner_rules_v147",
        "model_calls": 0,
        "full_runner": False,
        "full_worker_loop": False,
        "learning_admitted": False,
        "personal_memory_connected": False,
        "production": False,
    }

    def paused(reason):
        return {**base, "status": "PAUSED", "reason": reason}

    def permitted():
        try:
            current = json.loads(str(host.readResources()))
            age = current.get("ageMillis")
            return (
                host.allowed() is True
                and host.foregroundPending() is False
                and type(age) is int
                and 0 <= age <= 5000
                and admission(current)["status"] == "PASS"
            )
        except Exception:  # noqa: BLE001 - native authority boundary
            return False

    if not permitted():
        return paused("authority_or_resources")
    try:
        root = Path(directory).resolve()
        task_id, cycle = mission.get("task_id"), mission.get("cycle_id")
        if (
            not isinstance(task_id, str)
            or not re.fullmatch(r"task-[0-9a-f]{32}", task_id)
            or type(cycle) is not int
            or cycle < 1
        ):
            return paused("invalid_mission")
        worker = verify_worker(root, mission, reading, host)
        if worker.get("status") != "PASS" or worker.get("reused") is not True:
            return paused("verified_worker_required")
        if not permitted():
            return paused("authority_changed")
        parent = root / "runner-observations"
        segment = parent / "segments-v2"
        folder = segment / str((cycle - 1) // 128)
        target = folder / (task_id + ".json")
        if any(p.is_symlink() for p in (parent, segment, folder, target)):
            return paused("invalid_path")
        expected = {
            **base,
            "status": "PASS",
            "task_id": task_id,
            "cycle_id": cycle,
            "evidence_ref": worker["evidence_ref"],
            "canonical_runner": True,
            "trace_verified": True,
            "database_consistency": True,
        }
        if target.exists():
            if not target.is_file() or target.stat().st_size > 4096:
                return paused("invalid_receipt")
            report = json.loads(target.read_text(encoding="utf-8"))
            reference = report.pop("output_reference", None)
            if (
                report != expected
                or not isinstance(reference, str)
                or not re.fullmatch(r"output[.]json#sha256:[0-9a-f]{64}", reference)
            ):
                return paused("invalid_receipt")
            return (
                {**expected, "output_reference": reference, "reused": True}
                if permitted()
                else paused("authority_changed")
            )
        folder.mkdir(parents=True, exist_ok=True)
        if len(list(folder.glob("*.json"))) >= 128:
            return paused("segment_capacity")
        with TemporaryDirectory(prefix="staging-", dir=folder) as scratch:
            stage = Path(scratch)
            database = stage / "runner.sqlite3"
            if not permitted():
                return paused("authority_changed")
            runner = TriadeRunner(
                runs_dir=stage / "runs",
                db_path=database,
                config_path=stage / "missing.yml",
                use_ollama=False,
                local_only=True,
                isolated_cycle=True,
            )
            try:
                if not permitted():
                    return paused("authority_changed")
                outcome = runner.run(
                    "Hola",
                    source="synthetic_lab",
                    semantic_recall_enabled=False,
                    propose_neurons=False,
                )
            finally:
                runner.close()
            if (
                outcome.get("status") != "ok"
                or outcome.get("trace", {}).get("status") != "verified"
                or outcome.get("full_runner") is not False
                or outcome.get("learning_admitted") is not False
                or outcome.get("production") is not False
                or not permitted()
            ):
                return paused("runner_cycle_unverified")
            recovered = recover_isolated_cycle(database, Path(outcome["run_path"]))
            if (
                recovered.get("status") != "recovered"
                or recovered.get("scope") != "synthetic_rules_only"
                or recovered.get("database_consistency") is not True
                or recovered.get("artifact_consistency") is not True
                or not permitted()
            ):
                return paused("runner_recovery_unverified")
            report = {**expected, "output_reference": recovered["output_reference"]}
            staged = stage / "report.json"
            with staged.open("x", encoding="utf-8") as out:
                json.dump(report, out, sort_keys=True)
                out.flush()
                os.fsync(out.fileno())
            if (
                not permitted()
                or host.publishObservation(str(staged), str(target)) is not True
            ):
                return paused("publication_denied")
        return (
            {**report, "reused": False} if permitted() else paused("authority_changed")
        )
    except Exception:  # noqa: BLE001 - no result on uncertain evidence
        return paused("runner_or_evidence_unavailable")


def process_json(directory, mission, reading, host):
    return json.dumps(
        process(directory, json.loads(str(mission)), json.loads(str(reading)), host)
    )
