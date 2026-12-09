"""Host-side review of the exported Android curriculum database, not a live service."""

import json
import os
import sys
from hashlib import sha256
from pathlib import Path

from pv31_independent_review import digest
from pv31_integral_review import _load
from pv32_candidate_memory import recover
from pv35_resident_crystal import consolidate, restore
from pv35_resident_formation import compare
from pv35_resident_qualia import observe


class ReviewHost:
    """Synthetic review permission and resources; no inference interface."""

    def __init__(self, directory):
        self.directory = Path(directory)

    def allowed(self):
        return True

    def foregroundPending(self):
        return False

    def restLedgerPath(self):
        return str(self.directory / "pv35-review-no-ledger.json")

    def readResources(self):
        return json.dumps(
            {
                "ramMiB": 4096,
                "diskGiB": 10,
                "thermal": 0,
                "batteryPercent": 80,
                "charging": False,
                "cpuCount": 2,
                "lowMemory": False,
                "powerSave": False,
                "ageMillis": 0,
            }
        )


def _db_hash(directory):
    path = Path(directory) / "native-curriculum.sqlite3"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4194304:
        raise ValueError("invalid exported curriculum")
    return sha256(path.read_bytes()).hexdigest()


def measure(directory, candidates, candidate_id, *, resume=False):
    before = _db_hash(directory)
    host = ReviewHost(directory)
    record, curriculum, transfer = recover(candidates, candidate_id)
    qualia = observe(directory, host)
    if (
        qualia["status"] != "hypothesis_ready"
        or qualia["observation"]["completed"] != 24
        or qualia["observation"]["receipts_sha256"] != digest(curriculum["receipts"])
        or qualia["observation"]["pending_intent_sha256"] is not None
    ):
        raise ValueError("exported curriculum differs from reviewed evidence")
    diagnostic = compare(
        directory,
        candidates,
        host,
        curriculum,
        transfer,
        record["source_commit_claimed"],
    )
    if diagnostic["status"] != "diagnostic_ready":
        raise ValueError("integral diagnostic unavailable")
    if not resume:
        linked = consolidate(directory, candidates, host, candidate_id)
        if linked["status"] != "candidate_linked":
            raise ValueError("fresh consolidation required")
    crystal = restore(directory, candidates, host, candidate_id)
    if (
        crystal["formation_sha256"] != diagnostic["formation_sha256"]
        or crystal["symbolic_correct"] != 12
        or _db_hash(directory) != before
    ):
        raise ValueError("integral review mismatch")
    body = {
        "scope": "pv35_host_integral_review",
        "stage": "restore" if resume else "consolidate",
        "pid": os.getpid(),
        "candidate_id": candidate_id,
        "curriculum_database_sha256": before,
        "qualia_hypothesis_sha256": qualia["hypothesis_sha256"],
        "formation_sha256": diagnostic["formation_sha256"],
        "crystal_sha256": crystal["crystal_sha256"],
        "historical_model_correct": diagnostic["historical_model_correct"],
        "symbolic_correct": diagnostic["symbolic_correct"],
        "total": diagnostic["total"],
        "model_calls": 0,
        "review_host_synthetic": True,
        "android_service_verified": False,
        "physical_device_verified": False,
        "learning_admitted": False,
        "production": False,
    }
    return {**body, "measurement_sha256": digest(body)}


def verify(first, second):
    for row, stage in ((first, "consolidate"), (second, "restore")):
        body = {key: value for key, value in row.items() if key != "measurement_sha256"}
        if (
            digest(body) != row["measurement_sha256"]
            or body["scope"] != "pv35_host_integral_review"
            or body["stage"] != stage
            or body["model_calls"] != 0
            or body["symbolic_correct"] != body["total"]
            or body["total"] != 12
            or body["review_host_synthetic"] is not True
            or any(
                body[flag] is not False
                for flag in (
                    "android_service_verified",
                    "physical_device_verified",
                    "learning_admitted",
                    "production",
                )
            )
        ):
            raise ValueError("integral measurement contract")
    excluded = {"pid", "stage", "measurement_sha256"}
    if first["pid"] == second["pid"] or {
        k: v for k, v in first.items() if k not in excluded
    } != {k: v for k, v in second.items() if k not in excluded}:
        raise ValueError("integral recovery mismatch")
    return {
        "status": "evidence_consistent",
        "scope": "pv35_host_integral_review",
        "candidate_id": first["candidate_id"],
        "first_sha256": first["measurement_sha256"],
        "second_sha256": second["measurement_sha256"],
        "model_calls": 0,
        "distinct_pid_reported": True,
        "independent_process_attested": False,
        "android_service_verified": False,
        "learning_admitted": False,
        "production": False,
    }


if __name__ == "__main__":
    action = sys.argv[1]
    if action in ("measure", "restore"):
        result = measure(
            sys.argv[2],
            sys.argv[3],
            _load(sys.argv[4])["candidate_id"],
            resume=action == "restore",
        )
    elif action == "verify":
        result = verify(_load(sys.argv[2]), _load(sys.argv[3]))
    else:
        raise ValueError("unknown review operation")
    print(json.dumps(result, sort_keys=True, allow_nan=False))
