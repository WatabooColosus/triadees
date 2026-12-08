"""Controlled maintenance admission fixtures; no real user data or services."""

import unittest
from threading import Event, Thread

from pv26_maintenance_dispatch import MaintenanceDispatch

from triade.runtime.event_scheduler import EventDrivenScheduler


def resources(**changes):
    return {
        "ramMiB": 3072,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
        "ageMillis": 0,
        **changes,
    }


class MaintenanceDispatchTests(unittest.TestCase):
    def setUp(self):
        self.scheduler = EventDrivenScheduler(clock=lambda: 100.0)
        self.seen = []
        self.scheduler.add_job(
            "fixture",
            lambda: self.seen.append("run"),
            interval_seconds=60,
            run_immediately=True,
        )
        self.dispatch = MaintenanceDispatch(self.scheduler)

    def step(self, **changes):
        return self.dispatch.step(
            **{
                "permitted": lambda: True,
                "foreground_pending": lambda: False,
                "read_resources": resources,
                **changes,
            }
        )

    def test_denied_turns_preserve_deadline_and_resume(self):
        for options, reason in (
            ({"permitted": lambda: False}, "permit"),
            ({"foreground_pending": lambda: True}, "foreground"),
            ({"foreground_pending": lambda: None}, "foreground"),
            ({"read_resources": lambda: resources(ageMillis=5001)}, "telemetry"),
            ({"read_resources": lambda: resources(ramMiB=1000)}, "resources"),
            ({"read_resources": lambda: resources(thermal=3)}, "resources"),
        ):
            result = self.step(**options)
            self.assertEqual(result["status"], "DEFERRED")
            self.assertEqual(result["reason"], reason)
            self.assertEqual(self.scheduler.next_due_time(), 100.0)
            self.assertEqual(self.seen, [])
        result = self.step()
        self.assertEqual(result["status"], "DISPATCHED")
        self.assertFalse(result["runner_connected"])
        self.assertEqual(self.seen, ["run"])
        self.assertEqual(self.step()["status"], "IDLE")

    def test_revocation_and_foreground_during_sampling(self):
        for key, values, reason in (
            ("permitted", (True, False), "permit"),
            ("foreground_pending", (False, True), "foreground"),
        ):
            sequence = iter(values)
            result = self.step(**{key: lambda sequence=sequence: next(sequence)})
            self.assertEqual(result["reason"], reason)
            self.assertEqual(self.scheduler.next_due_time(), 100.0)
        self.assertEqual(self.seen, [])

    def test_contention_and_reentry_do_not_wait(self):
        entered, release = Event(), Event()
        observed = []

        def sample():
            entered.set()
            observed.append(self.step()["reason"])
            if not release.wait(5):
                raise RuntimeError("fixture timeout")
            return resources()

        def worker():
            observed.append(self.step(read_resources=sample)["status"])

        thread = Thread(target=worker)
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.step()["reason"], "turn_busy")
        finally:
            release.set()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(observed, ["turn_busy", "DISPATCHED"])
        self.assertEqual(self.seen, ["run"])

    def test_sampling_failure_releases_turn(self):
        def fail():
            raise RuntimeError("fixture")

        with self.assertRaises(RuntimeError):
            self.step(read_resources=fail)
        self.assertEqual(self.seen, [])
        self.assertEqual(self.step()["status"], "DISPATCHED")
