"""One bounded observation turn using the original autonomous queue.

No full WorkerLoop, background thread, inference, external effects or native
authority. Use only with an isolated synthetic laboratory database.
"""

from threading import Lock

from mobile_governor import admission

from triade.constitution.mobile_authority import review_mobile_task
from triade.db import sqlite3
from triade.runtime.cancellation import CancellationToken
from triade.runtime.live_heartbeat import LiveHeartbeat
from triade.runtime.task_leases import AutonomousTaskStore


class WorkerObservationLab:
    def __init__(
        self, *, db_path, host, read_resources, worker_id, persist_heartbeat=False
    ):
        self._store = AutonomousTaskStore(db_path)
        self._host = host
        self._read_resources = read_resources
        self._worker_id = worker_id
        self._gate = Lock()
        self._heartbeat = LiveHeartbeat(db_path) if persist_heartbeat else None
        self._last_ram = None

    def _allowed(self):
        try:
            decision = review_mobile_task("pulse_check", self._host)
            reading = self._read_resources()
            age = reading.get("ageMillis")
            allowed = (
                decision["admitted"]
                and type(age) is int
                and 0 <= age <= 5000
                and admission(reading)["status"] == "PASS"
            )
            self._last_ram = reading["ramMiB"] if allowed else None
            return allowed
        except Exception:  # noqa: BLE001 - foreign host boundary fails closed
            return False

    def tick(self, cancellation=None):
        base = {
            "scope": "synthetic_worker_observation",
            "full_worker_loop": False,
            "native_execution_authorized": False,
            "learning_admitted": False,
        }
        if not self._gate.acquire(blocking=False):
            return {**base, "status": "deferred", "reason": "busy"}
        try:
            token = CancellationToken(
                external_check=lambda: (
                    (cancellation is not None and cancellation.cancelled)
                    or not self._allowed()
                )
            )
            if token.cancelled:
                return {**base, "status": "deferred", "reason": "admission"}
            recovered = self._store.recover_expired_observation()
            if recovered is not None:
                return {**base, "status": "recovered", "task_id": recovered}
            if token.cancelled:
                return {**base, "status": "deferred", "reason": "admission"}
            task = self._store.claim(
                self._worker_id,
                lease_seconds=10,
                allowed_task_types={"pulse_check"},
                required_payload_hash=self._store.payload_hash(
                    {"scope": "synthetic_lab"}
                ),
            )
            if task is None:
                return {**base, "status": "idle"}
            identity = (
                task["task_id"],
                self._worker_id,
                task["lease_generation"],
            )
            if token.cancelled or task["payload"] != {"scope": "synthetic_lab"}:
                changed = self._store.defer_unstarted(
                    *identity, "mobile_observation_not_admitted"
                )
                return {
                    **base,
                    "status": "deferred" if changed else "lease_lost",
                    "task_id": task["task_id"],
                }
            if not self._store.start_live(*identity):
                return {**base, "status": "lease_lost"}
            if token.cancelled:
                return {**base, "status": "discarded", "task_id": task["task_id"]}
            # A constant-size read-only database probe, not a full integrity scan.
            with sqlite3.connect(
                self._store.db_path.resolve().as_uri() + "?mode=ro", uri=True
            ) as conn:
                observed = conn.execute("SELECT 1").fetchone()[0] == 1
            if not observed or token.cancelled:
                # Leave the lease to canonical expiry recovery. Do not publish
                # an observation or mark an unverified result as completed.
                return {
                    **base,
                    "status": "discarded",
                    "task_id": task["task_id"],
                }
            changed = self._store.mark_observed_live(
                *identity,
                "synthetic_db_read_ok",
                heartbeat_ram_mib=self._last_ram if self._heartbeat else None,
            )
            return {
                **base,
                "status": "observed" if changed else "lease_lost",
                "task_id": task["task_id"],
                "lease_generation": task["lease_generation"],
            }
        finally:
            self._gate.release()
