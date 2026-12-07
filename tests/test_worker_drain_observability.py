"""Bounded drain evidence is separate from completion status."""

from triade.runtime.backpressure import QueueDrainBudget
from triade.workers.worker_loop import WorkerLoop


def test_drain_observation_reports_task_and_type_limits():
    budget = QueueDrainBudget(max_tasks=1, max_seconds=2, per_type=1)
    budget.record("pulse_check")
    observed = WorkerLoop._drain_observation(budget)
    assert observed["claimed"] == 1
    assert observed["claimed_by_type"] == {"pulse_check": 1}
    assert observed["task_limit_reached"] is True
    assert observed["type_limits_reached"] == ["pulse_check"]
    assert observed["max_seconds"] == 2
    assert observed["max_tasks"] == 1


def test_drain_observation_reports_expired_time_without_claims():
    budget = QueueDrainBudget(max_tasks=20, max_seconds=2, per_type=4)
    budget.started -= 3
    observed = WorkerLoop._drain_observation(budget)
    assert observed["time_limit_reached"] is True
    assert observed["elapsed_seconds"] >= 2
    assert observed["task_limit_reached"] is False
    assert observed["claimed"] == 0
