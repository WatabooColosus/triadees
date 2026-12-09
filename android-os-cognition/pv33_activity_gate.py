"""Shared advisory for bounded experimental activity; not execution authority."""

import json

from mobile_governor import admission
from pv29_metabolic_coordination import review


def assess(host, activity):
    base = {
        "scope": "pv33_activity_advisory",
        "activity": activity,
        "execution_authorized": False,
        "production": False,
        "learning_admitted": False,
    }

    def paused(reason):
        return {**base, "status": "PAUSED", "reason": reason}

    if activity not in ("symbolic", "education"):
        return paused("unsupported_activity")
    try:
        if host.allowed() is not True or host.foregroundPending() is not False:
            return paused("authority")
        if activity == "education" and host.modelPresent() is not True:
            return paused("model_missing")
        reading = json.loads(str(host.readResources()))
        age = reading.get("ageMillis")
        if (
            type(age) is not int
            or not 0 <= age <= 5000
            or admission(reading)["status"] != "PASS"
        ):
            return paused("resources")
        if activity == "education" and (
            reading["ramMiB"] < 3072
            or reading["thermal"] != 0
            or (reading["batteryPercent"] < 50 and not reading["charging"])
        ):
            return paused("resources")
        shared = review(
            str(host.restLedgerPath()),
            reading,
            permitted=host.allowed() is True,
            foreground_pending=host.foregroundPending(),
        )
        if shared["status"] in ("BLOCKED", "PAUSED"):
            return paused("shared_metabolism:" + shared["reason"])
        if shared["status"] not in ("UNAVAILABLE", "OBSERVE_ONLY"):
            return paused("metabolism_unknown")
        if host.allowed() is not True or host.foregroundPending() is not False:
            return paused("authority")
        return {
            **base,
            "status": "REVIEW_READY",
            "reason": "bounded_activity_only",
            "metabolic_observation": shared["status"],
            "owner_reservation_required": activity == "education",
            "model_required": activity == "education",
        }
    except Exception:  # noqa: BLE001 - foreign host boundary fails closed
        return paused("host_unavailable")
