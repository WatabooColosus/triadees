"""PV33.2: externally driven native curriculum turn, not a resident service."""

import json
from pathlib import Path
from threading import Lock

from pv31_native_curriculum import step
from pv33_activity_gate import assess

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
                advisory = assess(host, "education")
                if advisory["status"] != "REVIEW_READY":
                    return deferred(advisory["reason"])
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

    def worker_turn_json(self, host):
        return json.dumps(self.worker_turn(host), sort_keys=True, allow_nan=False)
