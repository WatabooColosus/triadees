"""F1.5.4a: original dispatcher pool, isolated host execution only."""

import json
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_worker_mission_probe import observe_database

from triade.runtime.task_leases import AutonomousTaskStore
from triade.workers import concurrency

WORKER = "f1-pool-host"


def reap(pool, expected):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        finished = pool.collect_finished()
        if finished:
            assert len(finished) == 1 and finished[0][0] == expected
            return finished[0][1]
        pool.wait_for_slot(0.1)
    raise AssertionError("pool future did not finish")


def run(package):
    expected = package / "triade/workers/concurrency.py"
    assert Path(concurrency.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-dispatch-") as folder:
        db = Path(folder) / "queue.db"
        store = AutonomousTaskStore(db)
        pool = concurrency.GovernedTaskPool(concurrency.ConcurrencySettings.serial())
        entered = threading.Event()
        release = threading.Event()
        caller = threading.get_ident()
        first = store.enqueue("pulse_check", {}, idempotency_key="first")
        second = store.enqueue("pulse_check", {}, idempotency_key="second")
        first_id, second_id = first["task_id"], second["task_id"]
        claim = store.claim_task(first_id, WORKER)
        assert claim is not None
        generation = claim["lease_generation"]

        def observe():
            local = AutonomousTaskStore(db)
            assert local.start_live(first_id, WORKER, generation)
            entered.set()
            assert release.wait(10)
            assert threading.get_ident() != caller
            result = observe_database(db)
            assert local.mark_observed(first_id, WORKER, generation, "host_probe")
            return result

        def unexpected():
            raise AssertionError("denied task executed")

        try:
            decision = pool.submit(
                first_id, "pulse_check", {}, observe, lease_generation=generation
            )
            assert decision.admitted and entered.wait(10)
            competing = store.claim_task(second_id, WORKER)
            assert competing is not None
            second_generation = competing["lease_generation"]
            denied = pool.submit(
                second_id,
                "pulse_check",
                {},
                unexpected,
                lease_generation=second_generation,
            )
            assert not denied.admitted and denied.reason == "global_limit"
            assert store.defer_unstarted(
                second_id, WORKER, second_generation, "concurrency:global_limit"
            )
            assert store.get(second_id)["attempt"] == 0
            release.set()
            assert reap(pool, first_id).result()["quick_check"] == ["ok"]
            assert store.get(first_id)["status"] == "observed"
            assert pool.registry.running_count() == 0

            def failing():
                raise RuntimeError("expected host fixture failure")

            assert pool.submit("error", "pulse_check", {}, failing).admitted
            error = reap(pool, "error").exception()
            assert isinstance(error, RuntimeError)
            assert pool.registry.running_count() == 0
            pool.stop_accepting()
            assert not pool.submit("closed", "pulse_check", {}, unexpected).admitted
        finally:
            release.set()
            report = pool.shutdown(wait_seconds=10)
        assert report["still_running"] == 0
        assert pool.pending_count() == 0
        return {
            "status": "PASS",
            "scope": "generated_host_original_governed_pool",
            "actual_thread_dispatch": True,
            "capacity_deferral_without_attempt": True,
            "observation_not_misreported_as_effect": True,
            "exception_releases_registry": True,
            "closed_pool_denies_dispatch": True,
            "android_host_authority_transferred": False,
            "full_worker_loop": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
