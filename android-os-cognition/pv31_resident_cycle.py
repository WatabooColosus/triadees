"""PV31.1: host-lab scheduler adapter, not an Android service or native permit."""

from threading import Lock

from pv30_cycle_lab import advance_cycle

from triade.runtime.event_scheduler import EventDrivenScheduler


class ResidentCycleTurn:
    """A fixed synthetic mission advanced only by an externally owned tick."""

    def __init__(self, educator, run_id, *, clock):
        self._educator = educator
        self._run_id = run_id
        self._gate = Lock()
        self._scheduler = EventDrivenScheduler(clock=clock)
        self._scheduler.add_job(
            "pv31_neuronal_cycle",
            self._advance,
            interval_seconds=60,
            run_immediately=True,
        )

    def _advance(self):
        return advance_cycle(self._educator, self._run_id)

    def worker_turn(self):
        """Single tick for the canonical scheduler, without a nested schedule."""
        if not self._gate.acquire(blocking=False):
            return {"status": "deferred", "reason": "turn_busy"}
        try:
            return self._advance()
        finally:
            self._gate.release()

    def step(self):
        base = {
            "scope": "pv31_synthetic_resident_turn",
            "production_activated": False,
            "full_worker_loop": False,
            "native_execution_attested": False,
            "learning_admitted": False,
            "promotion_allowed": False,
        }
        if not self._gate.acquire(blocking=False):
            return {**base, "status": "deferred", "reason": "turn_busy"}
        try:
            if not self._educator.plan._allowed():
                return {**base, "status": "deferred", "reason": "governor"}
            reason = self._educator.probe._check()
            if reason is not None:
                return {**base, "status": "deferred", "reason": reason}
            jobs = self._scheduler.execute_due(max_jobs=1)
            if not jobs:
                return {**base, "status": "idle"}
            job = jobs[0]
            if job["status"] != "ok":
                return {**base, "status": job["status"], "reason": "cycle_callback"}
            outcome = job["result"]
            return {**base, "status": outcome["status"], "cycle": outcome}
        finally:
            self._gate.release()
