"""Experimental Central review of a fixed maintenance mission.

Only a trusted host may supply packets and the existing maintenance turn.
Planning is not a native permission, and no user text creates a task.
"""

import json

from pv26_resident_maintenance import ResidentMaintenanceTurn

from triade.core.central import Central
from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.core.safety import Safety


def review_and_step(turn, packet, signals, memory, crystal):
    base = {
        "scope": "experimental_central_maintenance",
        "runner_connected": False,
        "production_activated": False,
        "mission_verified": False,
    }
    if not packet.run_id or {signals.run_id, memory.run_id, crystal.run_id} != {
        packet.run_id
    }:
        return {**base, "status": "BLOCKED", "reason": "cross_run"}
    if (
        packet.source != "trusted_maintenance_host"
        or signals.intent != "maintenance"
        or signals.risk != "low"
    ):
        return {**base, "status": "BLOCKED", "reason": "scope_or_risk"}
    plan = Central(model_client=None).plan(packet, signals, memory, crystal)
    safety = Safety().review(signals, plan, crystal, memory)
    if (
        plan.run_id != packet.run_id
        or safety.run_id != packet.run_id
        or plan.tools
        or safety.status != "approved"
        or safety.human_approval_required
    ):
        return {**base, "status": "BLOCKED", "reason": "central_safety_review"}
    result = turn.step()
    return {
        **base,
        "run_id": packet.run_id,
        "plan_reviewed": True,
        "safety": safety.status,
        "status": result["status"],
        "mission_verified": result["mission_verified"],
        "maintenance": result,
    }


def supervisor_step_json(directory, cycle_id, host):
    """Fixed native-host entry; no personal memory or model inference."""
    if host is None or host.allowed() is not True:
        return json.dumps({"status": "PAUSED", "reason": "authorization_unavailable"})
    packet = InputPacket(
        "Verificar integridad del registro metabólico.",
        source="trusted_maintenance_host",
    )
    signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", "low")
    memory = MemoryPacket(packet.run_id)
    crystal = Crystal().regulate(signals, memory)
    turn = ResidentMaintenanceTurn(
        directory,
        cycle_id,
        permitted=host.allowed,
        foreground_pending=host.foregroundPending,
        read_resources=lambda: json.loads(str(host.readResources())),
    )
    result = review_and_step(turn, packet, signals, memory, crystal)
    maintenance = result.get("maintenance", {})
    mission = maintenance.get("mission")
    if not isinstance(mission, dict):
        mission = {
            "status": "PAUSED" if result["status"] == "DEFERRED" else "BLOCKED",
            "reason": result.get("reason", maintenance.get("reason", "not_verified")),
        }
    return json.dumps(
        {
            **mission,
            "central_reviewed": result.get("plan_reviewed") is True,
            "mission_verified": result["mission_verified"],
            "runner_connected": False,
            "personal_memory_connected": False,
            "full_worker_loop": False,
        }
    )
