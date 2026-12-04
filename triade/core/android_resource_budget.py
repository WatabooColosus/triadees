"""Presupuestos experimentales Android Omega06.

Evalua elegibilidad fisica, nunca concede autorizaciones.
"""

import math

BUDGETS = {
    "light": (2.6, 55, 2),
    "io": (3.0, 45, 2),
    "embedding": (3.0, 45, 2),
    "build": (3.3, 45, 5),
}

def valid_number(value):
    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )

def evaluate(
    activity,
    probe,
    *,
    existing_mode,
    model_idle=False,
    maintenance_verified=False,
):
    def result(ok, reason):
        return {
            "activity": activity,
            "resource_eligible": ok,
            "reason": reason,
            "authorization_granted": False,
            "shadow_mode": True,
        }

    limits = probe.get("limits", {})
    thermal = probe.get("thermal", {})
    power = probe.get("power", {})

    ram = limits.get("ram_available_gb")
    disk = limits.get("disk_free_gb")

    chip = thermal.get("temperature_celsius")
    bat = thermal.get("battery_temperature_celsius")

    pct = power.get("battery_percent")
    ac = power.get("ac_connected")

    if existing_mode not in {
        "light_background",
        "balanced_background",
        "full_local",
        "full_local_guarded",
    }:
        return result(False, "original_governor_restricted")

    if not all(valid_number(x) for x in (
        ram, disk, chip, bat
    )):
        return result(False, "telemetry_missing")

    if (
        thermal.get("thermal_status") != "ok"
        or chip >= 65
        or bat >= 40
        or ram < 1.8
        or disk < 2
    ):
        return result(False, "physical_protection")

    if valid_number(pct) and pct < 25 and ac is not True:
        return result(False, "low_battery")

    if activity not in BUDGETS:
        return result(False, "activity_not_validated")

    min_ram, max_chip, min_disk = BUDGETS[activity]

    if ram < min_ram:
        return result(False, "ram_budget")

    if chip > max_chip:
        return result(False, "thermal_budget")

    if disk < min_disk:
        return result(False, "disk_budget")

    if activity in {"embedding", "build"}:
        if model_idle is not True:
            return result(False, "model_resource_busy")

    if activity == "build":
        if maintenance_verified is not True:
            return result(False, "maintenance_required")

    return result(True, "physical_budget_satisfied")
