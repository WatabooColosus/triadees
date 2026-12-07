"""Regression coverage for legacy mission-mode resource admission."""

import pytest

from triade.core.resource_governor import WORK_MODE_RANK, decide_work_mode


@pytest.mark.parametrize(
    ("ram", "disk", "battery", "thermal", "expected", "workers"),
    [
        (8.0, 20.0, 80, "ok", "balanced_background", True),
        (1.2, 20.0, 80, "ok", "light_background", True),
        (1.0, 20.0, 80, "ok", "cooldown", False),
        (8.0, 1.0, 80, "ok", "blocked", False),
        (8.0, 20.0, 10, "ok", "cooldown", False),
        (8.0, 20.0, 20, "ok", "observe_only", False),
        (8.0, 20.0, 80, "critical", "cooldown", False),
        (8.0, 20.0, 80, "high", "observe_only", False),
    ],
)
def test_legacy_missions_respect_resource_ceiling(
    ram, disk, battery, thermal, expected, workers, monkeypatch
):
    monkeypatch.setenv("TRIADE_SLOW_FULL_LOCAL", "0")
    probe = {
        "limits": {
            "ram_available_gb": ram,
            "disk_free_gb": disk,
            "tier": "high",
            "cpu_count": 8,
        },
        "power": {"battery_percent": battery, "ac_connected": False},
        "thermal": {"thermal_status": thermal},
    }
    blood = {"status": "ok", "can_reason": True, "can_embed": True}
    result = decide_work_mode(probe, blood, "execute_missions")
    assert result["requested_mode"] == "execute_missions"
    assert result["effective_mode"] == expected
    assert WORK_MODE_RANK[expected] <= WORK_MODE_RANK[result["allowed_mode"]]
    assert result["can_run_workers"] is workers
    assert ("run_workers" in result["allowed_actions"]) is workers
    if expected != "balanced_background":
        assert not result["can_nourish_neurons"]
        assert "write_artifacts" not in result["allowed_actions"]


def test_unknown_mode_fails_closed():
    probe = {"limits": {"ram_available_gb": 8, "disk_free_gb": 20}}
    result = decide_work_mode(probe, {"can_reason": True}, "unknown_mode")
    assert result["effective_mode"] == "blocked"
    assert not result["can_run_workers"]
    assert not result["can_write_artifacts"]
