"""Lab-only Android telemetry adapter for canonical native admission.

Does not collect telemetry, launch binaries, or authorize production inference.
The acquisition timestamp must use the same process monotonic clock.
"""

from __future__ import annotations

from typing import Any

from triade.core.resource_governor import decide_work_mode
from triade.learning.lab_native_admission import (
    NativeAdmission,
    admit_from_canonical_probe,
)


def admit_android_native(
    reading: dict[str, Any],
    *,
    requested: bool,
    working_set_mib: int,
) -> NativeAdmission:
    if not requested:
        return NativeAdmission(False, "symbolic_sufficient")
    if reading.get("lowMemory") is not False:
        return NativeAdmission(False, "android_memory_pressure_or_unknown")
    if reading.get("powerSave") is not False:
        return NativeAdmission(False, "android_power_save_or_unknown")
    thermal = reading.get("thermal")
    if type(thermal) is not int or thermal != 0:
        return NativeAdmission(False, "android_thermal_not_normal")
    ram = reading.get("ramMiB")
    if not isinstance(ram, (int, float)) or type(ram) not in (int, float):
        return NativeAdmission(False, "telemetry_incomplete")
    sample = {
        "sample_monotonic": reading.get("sampleMonotonic"),
        "limits": {
            "ram_available_gb": ram / 1024,
            "disk_free_gb": reading.get("diskGiB"),
            "cpu_count": reading.get("cpuCount"),
            "tier": "low",
        },
        "cpu": {"load_1min": reading.get("load1min")},
        "power": {
            "battery_percent": reading.get("batteryPercent"),
            "ac_connected": reading.get("charging"),
        },
        "thermal": {"thermal_status": "ok"},
    }
    # Validate freshness and complete telemetry before invoking the legacy
    # governor, whose desktop inputs do not always handle missing values.
    admission = admit_from_canonical_probe(
        requested=True,
        working_set_mib=working_set_mib,
        effective_mode="light_background",
        sample=sample,
    )
    if not admission.allowed:
        return admission
    decision = decide_work_mode(
        sample,
        {"status": "unavailable", "can_reason": False, "can_embed": False},
        requested_mode="light_background",
    )
    return admit_from_canonical_probe(
        requested=True,
        working_set_mib=working_set_mib,
        effective_mode=decision["effective_mode"],
        sample=sample,
    )
