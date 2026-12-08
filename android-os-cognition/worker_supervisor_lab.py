"""Caller-driven bounded supervisor. No service, native authority or background thread."""

from threading import Lock

from worker_observation_lab import WorkerObservationLab

from triade.runtime.cancellation import CancellationToken
from triade.runtime.event_scheduler import EventDrivenScheduler
from triade.runtime.live_heartbeat import LiveHeartbeat
from triade.runtime.task_leases import AutonomousTaskStore


class WorkerSupervisorLab:
    def __init__(self, *, db_path, host, read_resources, worker_id, clock):
        self._lock = Lock()
        self._stop = CancellationToken()
        self._store = AutonomousTaskStore(db_path)
        self._heartbeat = LiveHeartbeat(db_path)
        self._worker = WorkerObservationLab(
            db_path=db_path,
            host=host,
            read_resources=read_resources,
            worker_id=worker_id,
            persist_heartbeat=True,
        )
        self._scheduler = EventDrivenScheduler(clock=clock)
        self._scheduler.add_job(
            "pulse",
            lambda: self._worker.tick(self._stop),
            interval_seconds=5,
            run_immediately=True,
        )

    def submit_pulse(self, key):
        """Explicit event only, idempotent per caller-supplied key."""
        if not isinstance(key, str) or not 1 <= len(key) <= 80:
            raise ValueError("invalid pulse key")
        if self._stop.cancelled:
            raise RuntimeError("supervisor stopped")
        return self._store.enqueue(
            "pulse_check",
            {"scope": "synthetic_lab"},
            idempotency_key="synthetic-pulse:" + key,
        )

    def stop(self):
        self._stop.cancel()

    def poll(self):
        base = {
            "scope": "synthetic_worker_supervisor",
            "full_worker_loop": False,
            "native_execution_authorized": False,
            "background_service": False,
        }
        if not self._lock.acquire(blocking=False):
            return {**base, "status": "busy"}
        try:
            if self._stop.cancelled:
                return {**base, "status": "stopped"}
            due = self._scheduler.execute_due(max_jobs=1)
            if not due:
                return {**base, "status": "waiting"}
            job = due[0]
            if job["status"] != "ok":
                return {**base, "status": "error"}
            return {
                **base,
                "status": job["result"]["status"],
                "observation": job["result"],
            }
        finally:
            self._lock.release()

    def snapshot(self):
        pulse = self._heartbeat.snapshot()
        return {
            "scope": "synthetic_worker_supervisor",
            "stopped": self._stop.cancelled,
            "last_persisted_observation": pulse,
            "current_session_liveness_attested": False,
            "native_telemetry_attested": False,
            "production": False,
        }
