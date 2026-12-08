"""Exercise the canonical scheduler in the actual mobile Python package."""

import unittest

from triade.runtime.event_scheduler import EventDrivenScheduler


class SchedulerBudgetTests(unittest.TestCase):
    def test_one_callback_per_turn_preserves_priority_and_deadline(self):
        clock = [100.0]
        seen = []
        scheduler = EventDrivenScheduler(clock=lambda: clock[0])
        for name, priority in (("low", 90), ("high", 10), ("normal", 50)):
            scheduler.add_job(
                name,
                lambda name=name: seen.append(name),
                interval_seconds=60,
                priority=priority,
                run_immediately=True,
            )
        for expected in ("high", "normal", "low"):
            result = scheduler.execute_due(max_jobs=1)
            self.assertEqual([row["name"] for row in result], [expected])
            self.assertEqual(result[0]["status"], "ok")
            if expected != "low":
                self.assertEqual(scheduler.next_due_time(), 100.0)
        self.assertEqual(seen, ["high", "normal", "low"])
        self.assertEqual(scheduler.execute_due(max_jobs=1), [])
        self.assertEqual(scheduler.next_due_time(), 160.0)
        clock[0] = 160.0
        self.assertEqual(len(scheduler.execute_due()), 3)

    def test_invalid_budget_does_not_consume_jobs(self):
        scheduler = EventDrivenScheduler(clock=lambda: 100.0)
        scheduler.add_job(
            "pending", lambda: None, interval_seconds=10, run_immediately=True
        )
        for budget in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                scheduler.execute_due(max_jobs=budget)
        self.assertEqual(scheduler.next_due_time(), 100.0)
        self.assertEqual(len(scheduler.execute_due(max_jobs=1)), 1)

    def test_callback_failure_preserves_deferred_job(self):
        scheduler = EventDrivenScheduler(clock=lambda: 100.0)

        def fail():
            raise RuntimeError("fixture")

        scheduler.add_job(
            "failure", fail, interval_seconds=60, priority=1, run_immediately=True
        )
        scheduler.add_job(
            "next", lambda: "done", interval_seconds=60, run_immediately=True
        )
        self.assertEqual(scheduler.execute_due(max_jobs=1)[0]["status"], "error")
        self.assertEqual(scheduler.execute_due(max_jobs=1)[0]["result"], "done")


if __name__ == "__main__":
    unittest.main()
