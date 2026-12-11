"""Host-only admission probe using original concurrency and mobile policies."""

import json
import sys
from pathlib import Path

from mobile_governor import admission

from triade.constitution.mobile_authority import review_mobile_task
from triade.workers import concurrency


class FixtureHost:
    def __init__(self, allowed=True, foreground=False):
        self.permission = allowed
        self.foreground = foreground

    def allowed(self):
        return self.permission

    def foregroundPending(self):
        return self.foreground


def run(package):
    expected = package / "triade/workers/concurrency.py"
    assert Path(concurrency.__file__).resolve() == expected.resolve()
    assert not (package / "triade/workers/worker_loop.py").exists()
    reading = {
        "ramMiB": 3072,
        "diskGiB": 10,
        "thermal": 0,
        "batteryPercent": 80,
        "charging": False,
        "cpuCount": 8,
        "lowMemory": False,
        "powerSave": False,
    }
    assert admission(reading)["status"] == "PASS"
    for patch in (
        {"ramMiB": 1000},
        {"thermal": 4},
        {"batteryPercent": 20},
        {"lowMemory": True},
    ):
        assert admission({**reading, **patch})["status"] == "BLOCKED"
    decision = review_mobile_task("pulse_check", FixtureHost())
    assert decision["admitted"] is True
    assert decision["execution_authorized"] is False
    for host in (None, FixtureHost(False), FixtureHost(foreground=True)):
        assert review_mobile_task("pulse_check", host)["admitted"] is False
    for kind in ("goal_install", "goal_safe_command", "goal_lora_train", "unknown"):
        assert review_mobile_task(kind, FixtureHost())["admitted"] is False
    registry = concurrency.RunningTaskRegistry(
        concurrency.ConcurrencySettings.serial()
    )
    assert registry.try_admit("one", "pulse_check", lease_generation=1).admitted
    assert registry.try_admit("two", "pulse_check").reason == "global_limit"
    assert registry.release("one").lease_generation == 1
    assert registry.try_admit("two", "pulse_check").admitted
    registry.release("two")
    assert registry.running_count() == 0
    # Registry-only demonstration: no model is loaded or invoked.
    models = concurrency.RunningTaskRegistry(
        concurrency.ConcurrencySettings.conservative()
    )
    assert models.try_admit("a", "goal_research").admitted
    assert models.holds_key("resource:model")
    assert not models.try_admit("b", "neuron_education_cycle").admitted
    models.release("a")
    assert models.try_admit("b", "neuron_education_cycle").admitted
    models.release("b")
    return {
        "status": "PASS",
        "scope": "generated_host_worker_admission_fixture",
        "serial_registry": True,
        "model_exclusion": True,
        "resource_rejection_cases": 4,
        "authority_rejection_cases": 7,
        "native_authority_authenticated": False,
        "full_worker_loop": False,
        "execution_authorized": False,
        "production": False,
    }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
