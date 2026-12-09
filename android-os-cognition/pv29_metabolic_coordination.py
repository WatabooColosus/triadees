"""Restrictive shared advisory for workers and the Android supervisor."""

import json
from pathlib import Path

from mobile_governor import admission
from pv29_rest_ledger import RestLedger


def review(path, reading, *, permitted, foreground_pending):
    base = {
        "scope": "shared_metabolic_observation",
        "model_generation_allowed": False,
        "execution_authorized": False,
        "full_worker_loop": False,
        "physical_calibration_verified": False,
        "production": False,
    }
    result = {**base, "maintenance_advised": False}
    if permitted is not True or foreground_pending is not False:
        return {**result, "status": "PAUSED", "reason": "authority_or_priority"}
    age = reading.get("ageMillis") if isinstance(reading, dict) else None
    if (
        type(age) is not int
        or not 0 <= age <= 5000
        or admission(reading)["status"] != "PASS"
    ):
        return {**result, "status": "PAUSED", "reason": "resources"}
    try:
        record = RestLedger.inspect(Path(path))
    except (OSError, ValueError):
        return {**result, "status": "BLOCKED", "reason": "invalid_rest_ledger"}
    if record is None:
        return {**result, "status": "UNAVAILABLE", "reason": "no_recovery_record"}
    if record["state"] == "inflight":
        return {**result, "status": "PAUSED", "reason": "inflight_or_interrupted"}
    # A persisted duration is not a running countdown. Only the owning
    # Runner can assess its fresh recovery window and issue its own requests.
    return {
        **base,
        "status": "OBSERVE_ONLY",
        "reason": "persisted_rest_requires_owner_review",
        "recorded_minimum_seconds": record["delay_seconds"],
        "maintenance_advised": True,
        "remaining_rest_known": False,
    }


def review_json(path, reading, host):
    from pv29_metabolic_owner import inspect_owner

    result = review(
        str(path),
        json.loads(str(reading)),
        permitted=host.allowed() is True,
        foreground_pending=host.foregroundPending() is not False,
    )
    if (
        result["status"] in ("OBSERVE_ONLY", "PAUSED")
        and host.allowed() is True
        and host.foregroundPending() is False
    ):
        result["owner_observation"] = inspect_owner(
            str(path), int(host.elapsedMillis()), json.loads(str(reading))
        )
    return json.dumps(result)
