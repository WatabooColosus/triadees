"""Embedding availability must not bypass the resource governor."""

import pytest

from triade.core.resource_governor import decide_work_mode


@pytest.mark.parametrize(
    ("ram", "disk", "battery", "thermal", "requested", "allowed"),
    [
        (8.0, 20.0, 80, "ok", "balanced_background", True),
        (8.0, 20.0, 80, "ok", "light_background", True),
        (1.0, 20.0, 80, "ok", "full_local", False),
        (8.0, 1.0, 80, "ok", "full_local", False),
        (8.0, 20.0, 10, "ok", "full_local", False),
        (8.0, 20.0, 20, "ok", "full_local", False),
        (8.0, 20.0, 80, "high", "full_local", False),
        (8.0, 20.0, 80, "critical", "full_local", False),
        (8.0, 20.0, 80, "ok", "observe_only", False),
        (8.0, 20.0, 80, "ok", "unknown", False),
        (8.0, 1.0, 80, "ok", "execute_missions", False),
    ],
)
def test_embedding_resource_permission(
    ram, disk, battery, thermal, requested, allowed, monkeypatch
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
    result = decide_work_mode(probe, blood, requested)
    assert result["embedding_provider_available"] is True
    assert result["can_run_embeddings"] is allowed
    assert ("semantic_embedding" in result["allowed_actions"]) is allowed
    assert ("semantic_embedding" in result["blocked_actions"]) is not allowed


def test_missing_embedding_provider_never_granted():
    probe = {
        "limits": {
            "ram_available_gb": 8,
            "disk_free_gb": 20,
            "tier": "high",
            "cpu_count": 8,
        }
    }
    blood = {"status": "ok", "can_reason": True, "can_embed": False}
    result = decide_work_mode(probe, blood, "balanced_background")
    assert result["embedding_provider_available"] is False
    assert result["can_run_embeddings"] is False
    assert "semantic_embedding" in result["blocked_actions"]
