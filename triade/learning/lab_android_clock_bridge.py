"""Lab-only synchronous Android reading provenance; no production activation."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from triade.learning.lab_android_admission import admit_android_native
from triade.learning.lab_native_admission import NativeAdmission

_MAX_AGE_NS = 5_000_000_000


def _bind_reading(
    reading: dict[str, Any],
    *,
    boot_before: int,
    boot_after: int,
    monotonic_after: float,
) -> dict[str, Any] | None:
    if (
        reading.get("clock") != "android_elapsed_realtime_nanos"
        or reading.get("scope") != "android_app_process"
        or reading.get("sampleMonotonic") is not None
    ):
        return None
    start = reading.get("sampleStartedElapsedNanos")
    end = reading.get("sampleFinishedElapsedNanos")
    duration = reading.get("collectionDurationNanos")
    if type(start) is not int or type(end) is not int or type(duration) is not int:
        return None
    if not (
        0 <= boot_before <= start <= end <= boot_after
        and end - start == duration
        and boot_after - boot_before <= _MAX_AGE_NS
    ):
        return None
    # Conservative age includes the full synchronous bridge call, including
    # any suspend time measured by CLOCK_BOOTTIME. Never equate clock epochs.
    return {
        **reading,
        "sampleMonotonic": monotonic_after - (boot_after - boot_before) / 1_000_000_000,
    }


def admit_from_live_android_reading(
    read: Callable[[], dict[str, Any]],
    *,
    requested: bool,
    working_set_mib: int,
) -> NativeAdmission:
    """Trusted synchronous collector only; reject missing CLOCK_BOOTTIME."""
    if requested is not True:
        return NativeAdmission(False, "symbolic_sufficient")
    clock = getattr(time, "CLOCK_BOOTTIME", None)
    if clock is None:
        return NativeAdmission(False, "android_boot_clock_unavailable")
    try:
        before = time.clock_gettime_ns(clock)
        reading = read()
        after = time.clock_gettime_ns(clock)
        monotonic = time.monotonic()
        if not isinstance(reading, dict):
            return NativeAdmission(False, "android_reading_invalid")
        bound = _bind_reading(
            reading,
            boot_before=before,
            boot_after=after,
            monotonic_after=monotonic,
        )
    except Exception:  # noqa: BLE001 - foreign Java/Python collector boundary
        # Foreign collector exceptions are denials, not invented telemetry.
        return NativeAdmission(False, "android_reading_unavailable")
    if bound is None:
        return NativeAdmission(False, "android_reading_clock_unverified")
    decision = admit_android_native(
        bound, requested=True, working_set_mib=working_set_mib
    )
    if not decision.allowed:
        return decision
    # CLOCK_BOOTTIME includes suspend during the governor decision itself.
    try:
        final = time.clock_gettime_ns(clock)
    except (OSError, ValueError, OverflowError):
        return NativeAdmission(False, "android_boot_clock_unavailable")
    if final < after or final - before > _MAX_AGE_NS:
        return NativeAdmission(False, "android_reading_clock_unverified")
    return decision
