"""Regression: a single empty poll must not end an eligible once drain."""

from unittest.mock import Mock

import pytest

from triade.runtime.backpressure import QueueDrainBudget
from triade.workers.worker_loop import WorkerLoop


@pytest.mark.parametrize("once, expected", [(True, True), (False, False)])
def test_wait_for_capacity_after_empty_poll(once, expected):
    worker = Mock()
    pool = Mock()
    pool.pending_count.return_value = 1
    worker._reap_finished.side_effect = [0, 1]
    budget = QueueDrainBudget(max_tasks=4, max_seconds=2, per_type=2)
    result = WorkerLoop._wait_for_drain_capacity(
        worker, pool, {}, budget, once=once
    )
    assert result is expected
    assert pool.wait_for_slot.call_count == (2 if once else 1)


def test_wait_stops_when_budget_exhausted():
    worker = Mock()
    pool = Mock()
    budget = QueueDrainBudget(max_tasks=1, max_seconds=2, per_type=1)
    budget.record("system_debt_scan")
    assert not WorkerLoop._wait_for_drain_capacity(
        worker, pool, {}, budget, once=True
    )
    pool.wait_for_slot.assert_not_called()


def test_wait_stops_without_pending_work():
    worker = Mock()
    pool = Mock()
    pool.pending_count.return_value = 0
    worker._reap_finished.return_value = 0
    budget = QueueDrainBudget(max_tasks=4, max_seconds=2, per_type=2)
    assert not WorkerLoop._wait_for_drain_capacity(
        worker, pool, {}, budget, once=True
    )
    pool.wait_for_slot.assert_called_once()
