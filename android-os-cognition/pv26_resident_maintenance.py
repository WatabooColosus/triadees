"""Fixed maintenance mission binding for the experimental scheduler.

The host owns this instance and supplies authenticated permission and native
resource observations. It has no service, arbitrary task entry point, or model
execution. The canonical resident mission owns durable task identity and proof.
"""

from pathlib import Path

from pv26_maintenance_dispatch import MaintenanceDispatch
from resident_mission import governed_execute

from triade.runtime.event_scheduler import EventDrivenScheduler


class ResidentMaintenanceTurn:
    def __init__(
        self, directory, cycle_id, *, permitted, foreground_pending, read_resources
    ):
        if type(cycle_id) is not int or cycle_id <= 0:
            raise ValueError("invalid verified cycle identifier")
        self._root = Path(directory).resolve()
        self._cycle_id = cycle_id
        self._permitted = permitted
        self._foreground = foreground_pending
        self._resources = read_resources
        self._scheduler = EventDrivenScheduler()
        self._scheduler.add_job(
            "verify_metabolic_ledger",
            self._verify,
            interval_seconds=60,
            run_immediately=True,
        )
        self._dispatch = MaintenanceDispatch(self._scheduler)

    def _verify(self):
        # Recheck at the fixed handler boundary. This is cooperative admission,
        # not preemption or a native profile lock.
        reading = self._resources()
        age = reading.get("ageMillis") if isinstance(reading, dict) else None
        if (
            type(age) is not int
            or not 0 <= age <= 5000
            or self._permitted() is not True
            or self._foreground() is not False
        ):
            return {"status": "BLOCKED", "reason": "admission_changed"}
        return governed_execute(
            self._root,
            self._cycle_id,
            reading,
            permit=lambda: self._permitted() is True
            and self._foreground() is False,
        )

    def step(self):
        result = self._dispatch.step(
            permitted=self._permitted,
            foreground_pending=self._foreground,
            read_resources=self._resources,
        )
        # Scheduler success means a callback returned, not mission success.
        jobs = result["jobs"]
        mission = jobs[0].get("result") if jobs else None
        return {
            **result,
            "mission": mission if isinstance(mission, dict) else None,
            "mission_verified": isinstance(mission, dict)
            and mission.get("status") == "PASS",
            "production_activated": False,
        }
