"""PV33.2: externally driven native curriculum turn, not a resident service."""

import json
from pathlib import Path
from threading import Lock

from mobile_governor import admission
from pv31_native_curriculum import step

MIN_TURN_MILLIS = 5000


class ResidentEducationTurn:
    """Reuse persistent curriculum and metabolic owner; never start a scheduler."""

    def __init__(self, directory):
        root = Path(directory).absolute()
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("canonical isolated curriculum directory required")
        self._root = root
        self._gate = Lock()
        self._last_turn = None

    def worker_turn(self, host):
        base = {
            "scope": "pv33_experimental_resident_education_turn",
            "production": False,
            "learning_admitted": False,
            "promotion_allowed": False,
            "full_worker_loop": False,
            "native_execution_attested": False,
        }

        def deferred(reason):
            return {**base, "status": "DEFERRED", "reason": reason, "model_calls": 0}

        if not self._gate.acquire(blocking=False):
            return deferred("turn_busy")
        try:
            try:
                if host.allowed() is not True or host.foregroundPending() is not False:
                    return deferred("authority")
                if host.modelPresent() is not True:
                    return deferred("model_missing")
                reading = json.loads(str(host.readResources()))
                age = reading.get("ageMillis")
                if (
                    type(age) is not int
                    or not 0 <= age <= 5000
                    or admission(reading)["status"] != "PASS"
                    or reading["ramMiB"] < 3072
                    or reading["thermal"] != 0
                    or (reading["batteryPercent"] < 50 and not reading["charging"])
                ):
                    return deferred("resources")
                now = int(host.elapsedMillis())
                before = int(host.getCalls())
                if now < 0 or before < 0:
                    return deferred("invalid_host_counter")
                if self._last_turn is not None:
                    if now < self._last_turn:
                        return deferred("clock_discontinuity")
                    if now - self._last_turn < MIN_TURN_MILLIS:
                        return deferred("turn_interval")
                if host.allowed() is not True or host.foregroundPending() is not False:
                    return deferred("authority")
                self._last_turn = now
            except Exception:  # noqa: BLE001 - foreign host admission fails closed
                return deferred("host_unavailable")
            try:
                outcome = step(self._root, host)
                calls = int(host.getCalls()) - before
                if calls not in (0, 1):
                    raise ValueError("turn exceeded transport budget")
                if (
                    host.allowed() is not True
                    or host.foregroundPending() is not False
                    or (outcome["status"] == "MEASURED" and calls != 1)
                    or (outcome["status"] == "COMPLETE" and calls != 0)
                ):
                    return {
                        **base,
                        "status": "NOT_VERIFIED",
                        "reason": "authority_or_counter",
                        "model_calls": calls,
                    }
                return {
                    **base,
                    "status": outcome["status"],
                    "model_calls": calls,
                    "curriculum": outcome,
                }
            except Exception:  # noqa: BLE001 - do not retry an uncertain native call
                return {
                    **base,
                    "status": "NOT_VERIFIED",
                    "reason": "curriculum_or_transport",
                    "model_calls": None,
                }
        finally:
            self._gate.release()
