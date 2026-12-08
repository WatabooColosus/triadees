"""Experimental mobile policy boundary, not an execution capability."""

from triade.constitution.autonomy import AutonomyClass, authorize_task


def review_mobile_task(task_type: str, host=None) -> dict:
    """Ignore payload approvals and admit only the fixed observation policy.

    The caller must supply a native, session-bound host in production. This
    function does not authenticate arbitrary Python objects or issue permits.
    Execution must independently recheck native authority at effect boundaries.
    """
    decision = authorize_task(task_type)
    base = {
        "task_type": task_type,
        "autonomy_class": decision.autonomy_class.value,
        "admitted": False,
        "execution_authorized": False,
    }
    if (
        task_type != "pulse_check"
        or decision.autonomy_class is not AutonomyClass.AUTO_SAFE
    ):
        return {**base, "reason": "outside_mobile_observation_scope"}
    if host is None:
        return {**base, "reason": "native_authority_unavailable"}
    try:
        if host.allowed() is not True or host.foregroundPending() is not False:
            return {**base, "reason": "native_authority_denied"}
    except Exception:  # noqa: BLE001 - foreign host failures deny admission
        return {**base, "reason": "native_authority_unavailable"}
    return {**base, "admitted": True, "reason": "observation_policy_only"}
