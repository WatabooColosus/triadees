"""Resource Governor original with conservative Android admission.

Only bounded maintenance can be admitted here. No inference or desktop actions.
"""

import json
import math

from triade.core.resource_governor import decide_work_mode


def admission(reading):
    ram = reading.get("ramMiB")
    disk = reading.get("diskGiB")
    thermal = reading.get("thermal")
    battery = reading.get("batteryPercent")
    charging = reading.get("charging")
    cores = reading.get("cpuCount")
    numeric = (ram, disk, thermal, battery, cores)
    if (
        any(type(v) not in (int, float) or not math.isfinite(v) for v in numeric)
        or ram < 0
        or disk < 0
        or thermal not in range(7)
        or not 0 <= battery <= 100
        or cores < 1
        or type(charging) is not bool
        or type(reading.get("lowMemory")) is not bool
        or type(reading.get("powerSave")) is not bool
    ):
        return {"status": "BLOCKED", "reason": "telemetry_unavailable"}
    original = decide_work_mode(
        {
            "limits": {
                "ram_available_gb": ram / 1024,
                "disk_free_gb": disk,
                "tier": "low",
                "cpu_count": int(cores),
            },
            "power": {"battery_percent": battery, "ac_connected": charging},
            "thermal": {
                "thermal_status": "critical"
                if thermal >= 4
                else ("high" if thermal == 3 else "normal")
            },
        },
        {"status": "unavailable", "can_reason": False, "can_embed": False},
        requested_mode="light_background",
    )
    # Additional mobile restrictions cannot raise the canonical admission.
    blockers = []
    if ram < 1536 or reading["lowMemory"]:
        blockers.append("memory")
    if disk < 2:
        blockers.append("disk")
    if thermal >= 3:
        blockers.append("thermal")
    if reading["powerSave"] or (battery < 25 and not charging):
        blockers.append("energy")
    if not original["can_run_workers"]:
        blockers.append("canonical_governor")
    return {
        "status": "PASS" if not blockers else "BLOCKED",
        "scope": "bounded_maintenance_only",
        "effective_mode": original["effective_mode"],
        "reason": ",".join(blockers) if blockers else "maintenance_admitted",
        "canonical_reason": original["reason"],
        "model_generation_allowed": False,
        "full_worker_loop": False,
    }


# Experimental, owner-requested 1 GiB floor for explicit Android inference.
# This is available memory, not a certified peak allocation budget.
# Keep background work on the previous, more conservative profile.
MANUAL_START_RAM_MIB = 1024
MANUAL_ACTIVE_RAM_MIB = 1024
BACKGROUND_START_RAM_MIB = 2048
BACKGROUND_ACTIVE_RAM_MIB = 1536


def inference_resources(reading, *, minimum_ram_mib):
    """Resource observation only; never grants native execution authority."""
    if not isinstance(reading, dict):
        return "telemetry_unavailable"
    age = reading.get("ageMillis")
    if type(age) is not int or not 0 <= age <= 5000:
        return "telemetry_unavailable"
    decision = admission(reading)
    if decision["status"] != "PASS":
        # The desktop/maintenance policy may reject the experimental mobile
        # band solely for RAM. Never waive malformed telemetry, Android
        # lowMemory, energy, disk or thermal restrictions.
        blockers = set(decision["reason"].split(","))
        if not (
            minimum_ram_mib == MANUAL_START_RAM_MIB
            and blockers <= {"memory", "canonical_governor"}
            and MANUAL_START_RAM_MIB <= reading["ramMiB"] < 1536
            and reading["lowMemory"] is False
        ):
            return decision["reason"]
    if reading["thermal"] != 0:
        return "thermal"
    if reading["ramMiB"] < minimum_ram_mib:
        return "memory"
    return None


def admission_json(raw):
    return json.dumps(admission(json.loads(str(raw))))


def acquisition_admission(reading):
    """Separate download permission; never promote the maintenance scope."""
    result = {
        "scope": "explicit_model_acquisition_only",
        "download_allowed": False,
        "model_generation_allowed": False,
        "full_worker_loop": False,
    }
    if not isinstance(reading, dict):
        return {**result, "reason": "telemetry_unavailable"}
    age = reading.get("ageMillis")
    if type(age) is not int or not 0 <= age <= 5000:
        return {**result, "reason": "telemetry_unavailable"}
    if (
        reading.get("networkValidated") is not True
        or reading.get("metered") is not False
    ):
        return {**result, "reason": "network"}
    decision = admission(reading)
    if decision["status"] != "PASS":
        return {**result, "reason": "canonical_governor"}
    if reading.get("thermal") != 0:
        return {**result, "reason": "thermal"}
    return {**result, "download_allowed": True, "reason": "admitted"}


def acquisition_admission_json(raw):
    return json.dumps(acquisition_admission(json.loads(str(raw))))


def certify():
    base = {
        "ramMiB": 3072,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
    }
    good = admission(base)
    assert good["status"] == "PASS", good
    assert good["effective_mode"] == "light_background"
    cases = [
        {"ramMiB": 1400},
        {"lowMemory": True},
        {"diskGiB": 1},
        {"thermal": 3},
        {"thermal": 4},
        {"batteryPercent": 20},
        {"powerSave": True},
        {"thermal": -1},
        {"batteryPercent": None},
    ]
    for patch in cases:
        decision = admission({**base, **patch})
        assert decision["status"] == "BLOCKED", (patch, decision)
    return json.dumps(
        {
            "status": "PASS",
            "scope": "canonical_governor_android_policy_fixtures",
            "blocked_cases": len(cases),
            "allowed_cases": 1,
            "native_sensor_binding": False,
            "full_worker_loop": False,
        }
    )
