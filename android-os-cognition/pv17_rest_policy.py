"""Advisory rest policy for Android telemetry; never authorizes native work."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from triade.metabolism.contracts import MetabolicNeed
from triade.metabolism.policy import PolicyEngine

SECOND = 1_000_000_000
MAX_AGE = 5 * SECOND
RECOVERY_TIME = 15 * SECOND


@dataclass(frozen=True)
class RestState:
    last_sample_ns: int = -1
    healthy_since_ns: int | None = None
    healthy_samples: int = 0


def _number(value, minimum: float, maximum: float) -> bool:
    return (
        type(value) in (int, float) and isfinite(value) and minimum <= value <= maximum
    )


def advise(
    reading: dict,
    *,
    now_ns: int,
    previous: RestState,
    need: MetabolicNeed,
    policy: PolicyEngine,
    mode: str,
    max_gap_ns: int = 5 * SECOND,
) -> tuple[RestState, dict]:
    """Consume one fresh native-clock sample and produce a restrictive advisory."""
    if type(max_gap_ns) is not int or not SECOND <= max_gap_ns <= 35 * SECOND:
        raise ValueError("invalid sampling cadence")
    finish = reading.get("sampleFinishedElapsedNanos")
    start = reading.get("sampleStartedElapsedNanos")
    valid = (
        reading.get("clock") == "android_elapsed_realtime_nanos"
        and reading.get("scope") == "android_app_process"
        and type(now_ns) is int
        and type(finish) is int
        and type(start) is int
        and 0 <= start <= finish <= now_ns
        and now_ns - start <= MAX_AGE
        and finish > previous.last_sample_ns
        and _number(reading.get("ramMiB"), 0, 1048576)
        and _number(reading.get("diskGiB"), 0, 1048576)
        and _number(reading.get("batteryPercent"), 0, 100)
        and type(reading.get("thermal")) is int
        and 0 <= reading["thermal"] <= 6
        and all(
            type(reading.get(key)) is bool
            for key in ("lowMemory", "charging", "powerSave")
        )
    )
    state = previous
    reason = "telemetry_missing_stale_or_replayed"
    recommendation = "rest"
    if not valid:
        state = RestState(last_sample_ns=previous.last_sample_ns)
    else:
        state = RestState(last_sample_ns=finish)
        if reading["lowMemory"] or reading["ramMiB"] < 1024:
            reason = "memory_pressure"
        elif reading["thermal"] >= 3:
            reason = "thermal_pressure"
        elif reading["diskGiB"] < 2:
            reason = "disk_pressure"
        elif not reading["charging"] and reading["batteryPercent"] < 15:
            reason = "critical_battery"
        elif (
            reading["powerSave"]
            or reading["ramMiB"] < 1536
            or reading["thermal"] == 2
            or (not reading["charging"] and reading["batteryPercent"] < 25)
        ):
            recommendation = "observe"
            reason = "limited_resources"
        else:
            since = previous.healthy_since_ns
            if since is None or finish - previous.last_sample_ns > max_gap_ns:
                since = finish
                count = 1
            else:
                count = previous.healthy_samples + 1
            state = RestState(finish, since, count)
            reason = "recovery_window"
            recommendation = "observe"
            if count >= 4 and finish - since >= RECOVERY_TIME:
                allowed, policy_reason = policy.authorize(need, mode)
                if allowed and not policy.policy.dry_run:
                    recommendation = "eligible_for_native_review"
                    reason = "recovered"
                else:
                    reason = policy_reason or "dry_run"
    return state, {
        "recommendation": recommendation,
        "reason": reason,
        "healthy_samples": state.healthy_samples,
        "native_admission_required": True,
        "execution_authorized": False,
        "model_started": False,
        "bodega_write_authorized": False,
        "production_activated": False,
    }
