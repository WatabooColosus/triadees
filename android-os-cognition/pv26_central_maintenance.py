"""Experimental Central review of a fixed maintenance mission.

Only a trusted host may supply packets and the existing maintenance turn.
Planning is not a native permission, and no user text creates a task.
"""

from triade.core.central import Central
from triade.core.safety import Safety


def review_and_step(turn, packet, signals, memory, crystal):
    base = {
        "scope": "experimental_central_maintenance",
        "runner_connected": False,
        "production_activated": False,
        "mission_verified": False,
    }
    if (
        not packet.run_id
        or {signals.run_id, memory.run_id, crystal.run_id} != {packet.run_id}
    ):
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
