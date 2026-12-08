"""Experimental single-turn dispatch adapter; not a production execution grant.

The trusted host must own the scheduler and register only bounded maintenance
handlers. Native profile authority, authenticated scope and persistent task
fencing remain separate prerequisites. No threads or services are started here.
"""

from threading import Lock

from mobile_governor import admission


class MaintenanceDispatch:
    def __init__(self, scheduler):
        self._scheduler = scheduler
        self._gate = Lock()

    def step(self, *, permitted, foreground_pending, read_resources):
        """Nonblocking turn; never dequeue work while admission is denied."""
        base = {
            "scope": "experimental_maintenance_dispatch",
            "runner_connected": False,
            "full_worker_loop": False,
            "native_authority_connected": False,
            "model_generation_allowed": False,
        }
        if not self._gate.acquire(blocking=False):
            return {**base, "status": "DEFERRED", "reason": "turn_busy", "jobs": []}
        try:
            if permitted() is not True:
                return {**base, "status": "DEFERRED", "reason": "permit", "jobs": []}
            if foreground_pending() is not False:
                return {
                    **base,
                    "status": "DEFERRED",
                    "reason": "foreground",
                    "jobs": [],
                }
            reading = read_resources()
            age = reading.get("ageMillis") if isinstance(reading, dict) else None
            if type(age) is not int or not 0 <= age <= 5000:
                return {**base, "status": "DEFERRED", "reason": "telemetry", "jobs": []}
            decision = admission(reading)
            if decision["status"] != "PASS":
                return {
                    **base,
                    "status": "DEFERRED",
                    "reason": "resources",
                    "jobs": [],
                }
            # A foreground request or revocation may arrive while sampling.
            if permitted() is not True:
                return {**base, "status": "DEFERRED", "reason": "permit", "jobs": []}
            if foreground_pending() is not False:
                return {
                    **base,
                    "status": "DEFERRED",
                    "reason": "foreground",
                    "jobs": [],
                }
            jobs = self._scheduler.execute_due(max_jobs=1)
            return {**base, "status": "DISPATCHED" if jobs else "IDLE", "jobs": jobs}
        finally:
            self._gate.release()
