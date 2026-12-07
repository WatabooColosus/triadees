"""Conservative admission for optional native reporting in the lab.

The caller supplies a fresh resource sample and an independently measured
working-set bound. This is not the Android telemetry collector, a GPU budget,
or proof that the operating system reserves memory for the model.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Any

_NATIVE_SLOT = threading.Lock()


@dataclass(frozen=True, slots=True)
class NativeAdmission:
    allowed: bool
    reason: str


def _finite_number(value: Any) -> bool:
    return (
        type(value) in (int, float) and -1e12 <= value <= 1e12 and math.isfinite(value)
    )


def admit_native_report(
    *,
    sample: dict[str, Any],
    sample_age_seconds: float,
    working_set_mib: int,
    requested: bool,
) -> NativeAdmission:
    """Fail closed for missing mobile telemetry or insufficient headroom."""
    if not requested:
        return NativeAdmission(False, "symbolic_sufficient")
    if not _finite_number(sample_age_seconds) or not 0 <= sample_age_seconds <= 5:
        return NativeAdmission(False, "stale_telemetry")
    if type(working_set_mib) is not int or not 1 <= working_set_mib <= 4096:
        return NativeAdmission(False, "working_set_unknown")
    try:
        ram = sample["limits"]["ram_available_gb"]
        disk = sample["limits"]["disk_free_gb"]
        cpu_count = sample["limits"]["cpu_count"]
        load = sample["cpu"]["load_1min"]
        battery = sample["power"]["battery_percent"]
        ac = sample["power"]["ac_connected"]
        thermal = sample["thermal"]["thermal_status"]
    except (KeyError, TypeError):
        return NativeAdmission(False, "telemetry_incomplete")
    if not all(_finite_number(x) for x in (ram, disk, load, battery)):
        return NativeAdmission(False, "telemetry_incomplete")
    if (
        type(cpu_count) is not int
        or not 1 <= cpu_count <= 256
        or type(ac) is not bool
        or not 0 <= battery <= 100
        or load < 0
        or ram < 0
        or disk < 0
    ):
        return NativeAdmission(False, "telemetry_invalid")
    if thermal != "ok":
        return NativeAdmission(False, "thermal_not_verified_normal")
    if battery < 25 and not ac:
        return NativeAdmission(False, "battery_low")
    if disk < 2:
        return NativeAdmission(False, "disk_low")
    if ram * 1024 < working_set_mib + 1024:
        return NativeAdmission(False, "ram_reserve")
    if load > cpu_count * 2:
        return NativeAdmission(False, "cpu_pressure")
    return NativeAdmission(True, "optional_native_allowed")


def run_serial_native_report(reporter: Any, value: int) -> tuple[bool, str]:
    """One optional callback per process; callers must enforce admission first."""
    if not _NATIVE_SLOT.acquire(blocking=False):
        return False, ""
    try:
        return True, reporter(value)
    finally:
        _NATIVE_SLOT.release()


def admit_from_canonical_probe(
    *,
    requested: bool,
    working_set_mib: int,
    effective_mode: str,
    sample: dict[str, Any],
) -> NativeAdmission:
    """Respect the existing runtime ceiling and the actual cached sample age."""
    if not requested:
        return NativeAdmission(False, "symbolic_sufficient")
    if effective_mode not in (
        "light_background",
        "balanced_background",
        "full_local",
        "full_local_guarded",
    ):
        return NativeAdmission(False, "runtime_mode_denied")
    stamp = sample.get("sample_monotonic")
    if not isinstance(stamp, (int, float)) or not _finite_number(stamp):
        return NativeAdmission(False, "stale_telemetry")
    return admit_native_report(
        sample=sample,
        sample_age_seconds=time.monotonic() - stamp,
        working_set_mib=working_set_mib,
        requested=requested,
    )
