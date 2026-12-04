"""Resource Probe · lectura segura de hardware, energía y carga del sistema."""

from __future__ import annotations

import copy
import os
import platform
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from triade.core.accelerator_probe import probe_battery, probe_nvidia


def _linux_load_avg() -> dict[str, Any]:
    try:
        text = (
            Path("/proc/loadavg").read_text(encoding="utf-8", errors="ignore").strip()
        )
        parts = text.split()
        if len(parts) >= 3:
            return {
                "load_1min": float(parts[0]),
                "load_5min": float(parts[1]),
                "load_15min": float(parts[2]),
                "running_processes": parts[3] if len(parts) > 3 else None,
            }
    except (OSError, ValueError):
        pass
    return {"load_1min": None, "load_5min": None, "load_15min": None}


def _linux_power() -> dict[str, Any]:
    power_supply = Path("/sys/class/power_supply")
    if not power_supply.is_dir():
        return {
            "ac_connected": None,
            "battery_percent": None,
            "battery_status": None,
            "power_source": None,
        }
    ac_connected = None
    battery_percent = None
    battery_status = None
    power_source = None
    for entry in power_supply.iterdir():
        try:
            type_file = entry / "type"
            if not type_file.exists():
                continue
            ptype = type_file.read_text(encoding="utf-8", errors="ignore").strip()
            if ptype == "Mains":
                online = (
                    (entry / "online")
                    .read_text(encoding="utf-8", errors="ignore")
                    .strip()
                )
                ac_connected = online == "1"
                if ac_connected:
                    power_source = "AC"
            elif ptype == "Battery":
                capacity = entry / "capacity"
                status_file = entry / "status"
                if capacity.exists():
                    battery_percent = float(
                        capacity.read_text(encoding="utf-8", errors="ignore").strip()
                    )
                if status_file.exists():
                    battery_status = status_file.read_text(
                        encoding="utf-8", errors="ignore"
                    ).strip()
                if power_source is None:
                    if battery_status == "Discharging":
                        power_source = "battery"
                    elif battery_status == "Charging":
                        power_source = "AC"
                    else:
                        power_source = (
                            battery_status.lower() if battery_status else "unknown"
                        )
        except (OSError, ValueError):
            continue
    return {
        "ac_connected": ac_connected,
        "battery_percent": battery_percent,
        "battery_status": battery_status,
        "power_source": power_source or "unknown",
    }


def _linux_thermal() -> dict[str, Any]:
    thermal_zones = Path("/sys/class/thermal")
    if not thermal_zones.is_dir():
        return {"thermal_status": None, "temperature_celsius": None}
    temps: list[float] = []
    for entry in sorted(thermal_zones.iterdir()):
        if not entry.name.startswith("thermal_zone"):
            continue
        temp_file = entry / "temp"
        if temp_file.exists():
            try:
                raw = temp_file.read_text(encoding="utf-8", errors="ignore").strip()
                celsius = float(raw) / 1000.0
                if 0 < celsius < 120:
                    temps.append(celsius)
            except (OSError, ValueError):
                continue
    if temps:
        avg = round(sum(temps) / len(temps), 1)
        max_temp = max(temps)
        status = "ok" if max_temp < 85 else "high" if max_temp < 95 else "critical"
        return {"thermal_status": status, "temperature_celsius": avg}
    return {"thermal_status": None, "temperature_celsius": None}


def _android_thermal() -> dict[str, Any]:
    chip = []
    battery = None

    for zone in Path("/sys/class/thermal").glob("thermal_zone*"):
        try:
            name = (zone / "type").read_text().strip()
            temp = float((zone / "temp").read_text()) / 1000
        except (OSError, ValueError):
            continue

        if not 0 < temp < 120:
            continue

        if name == "battery":
            battery = temp
        elif name.startswith(("cpu-", "cpuss-", "gpuss-")) or name == "cpu_therm":
            chip.append(temp)

    peak = max(chip, default=None)
    status = None

    if peak is not None or battery is not None:
        status = "ok"

    if (peak or 0) >= 75 or (battery or 0) >= 42:
        status = "high"

    if (peak or 0) >= 85 or (battery or 0) >= 45:
        status = "critical"

    return {
        "thermal_status": status,
        "temperature_celsius": peak,
        "battery_temperature_celsius": battery,
        "thermal_source": "android_sysfs",
    }


def _linux_disk_free() -> tuple[float, float]:
    try:
        usage = shutil.disk_usage(".")
        return round(usage.total / 1024**3, 2), round(usage.free / 1024**3, 2)
    except OSError:
        return 0.0, 0.0


def _build_resource_probe_uncached() -> dict[str, Any]:
    """Lee de forma segura hardware, energía, carga y temperatura.

    Sin shell=True. Sin comandos del usuario. Fallback seguro.
    """
    from triade.models.hardware_profile import HardwareProfiler

    warnings: list[str] = []

    # Hardware
    hw = HardwareProfiler().detect()
    hw_dict = hw.to_dict() if hasattr(hw, "to_dict") else {}

    # CPU
    cpu_count = os.cpu_count() or 1
    load = (
        _linux_load_avg()
        if platform.system().lower() == "linux"
        else {"load_1min": None}
    )

    # Memory
    ram_total_gb = hw_dict.get("ram_total_gb", 0.0)
    ram_available_gb = hw_dict.get("ram_available_gb", 0.0)
    mem_pct = (
        round((1 - ram_available_gb / max(ram_total_gb, 1)) * 100, 1)
        if ram_total_gb > 0
        else None
    )

    # Disk
    disk_total, disk_free = _linux_disk_free()

    # GPU
    gpus_raw = hw_dict.get("gpus", [])
    # En Windows el perfil puede no resolver WMIC aunque nvidia-smi sí tenga
    # telemetría. Expón ese dispositivo observado sin inventar VRAM.
    gpu_telemetry = probe_nvidia()
    if not gpus_raw and gpu_telemetry.get("status") == "ok":
        gpus_raw = [
            {
                "name": "NVIDIA GPU",
                "vendor": "NVIDIA",
                "vram_total_gb": float(device.get("total_mib") or 0) / 1024,
            }
            for device in gpu_telemetry.get("devices", [])
        ]
    gpu_info = {
        "telemetry": gpu_telemetry,
        "count": len(gpus_raw),
        "devices": [
            {
                "name": g.get("name", "unknown"),
                "vram_gb": g.get("vram_total_gb", 0.0),
                "vendor": g.get("vendor", "unknown"),
            }
            for g in gpus_raw
        ],
        "total_vram_gb": round(sum(g.get("vram_total_gb", 0.0) for g in gpus_raw), 2),
    }

    # Power
    power = _linux_power() if platform.system().lower() == "linux" else probe_battery()

    # Thermal
    thermal = (
        _android_thermal()
        if platform.system().lower() == "android"
        else _linux_thermal()
        if platform.system().lower() == "linux"
        else {"thermal_status": None, "temperature_celsius": None}
    )

    # Limits
    limits = {
        "ram_available_gb": ram_available_gb,
        "disk_free_gb": disk_free,
        "cpu_count": cpu_count,
        "tier": hw_dict.get("tier", "unknown"),
    }

    if ram_available_gb < 2:
        warnings.append(f"RAM disponible baja ({ram_available_gb} GB).")
    if disk_free < 2:
        warnings.append(f"Disco libre bajo ({disk_free} GB).")
    battery_percent = power.get("battery_percent")
    if (
        isinstance(battery_percent, (int, float))
        and battery_percent < 25
        and not power.get("ac_connected")
    ):
        warnings.append(f"Batería baja ({battery_percent}%) sin AC.")
    load_1min = load.get("load_1min")
    if isinstance(load_1min, (int, float)) and cpu_count and load_1min > cpu_count * 2:
        warnings.append(f"Load average alto ({load_1min}) para {cpu_count} CPUs.")
    if thermal.get("thermal_status") == "critical":
        warnings.append(
            f"Temperatura crítica ({thermal.get('temperature_celsius')}°C)."
        )
    if thermal.get("thermal_status") == "high":
        warnings.append(
            f"Temperatura elevada ({thermal.get('temperature_celsius')}°C)."
        )

    return {
        "status": "ok",
        "generated_at": __import__("datetime").datetime.now().__str__(),
        "hardware": {
            "os": hw_dict.get("os_name"),
            "tier": hw_dict.get("tier"),
            "capability_status": hw_dict.get("capability_status"),
            "notes": hw_dict.get("notes", []),
        },
        "cpu": {
            "count": cpu_count,
            "physical_cores": hw_dict.get("cpu_physical_cores", 0),
            "load_1min": load.get("load_1min"),
            "load_5min": load.get("load_5min"),
            "load_15min": load.get("load_15min"),
        },
        "memory": {
            "total_gb": ram_total_gb,
            "available_gb": ram_available_gb,
            "used_percent": mem_pct,
        },
        "disk": {
            "total_gb": disk_total,
            "free_gb": disk_free,
        },
        "gpu": gpu_info,
        "power": power,
        "thermal": thermal,
        "limits": limits,
        "warnings": warnings,
    }


_PROBE_CACHE_LOCK = threading.Lock()
_PROBE_CACHE: tuple[float, dict[str, Any]] | None = None


def build_resource_probe() -> dict[str, Any]:
    """Devuelve una muestra compartida breve para mantener coherencia sistémica.

    Los órganos consultan este probe desde hilos distintos. Sin una ventana
    corta, una variación normal de RAM hacía que el metabolismo, workers y UI
    publicaran modos diferentes para el mismo instante. La caché expira rápido
    para seguir adaptándose al hardware y nunca persiste datos.
    """
    global _PROBE_CACHE
    try:
        ttl = max(0.0, float(os.getenv("TRIADE_RESOURCE_PROBE_CACHE_SECONDS", "2")))
    except ValueError:
        ttl = 2.0
    now = time.monotonic()
    with _PROBE_CACHE_LOCK:
        if _PROBE_CACHE is not None and now - _PROBE_CACHE[0] < ttl:
            return copy.deepcopy(_PROBE_CACHE[1])
    sample = _build_resource_probe_uncached()
    with _PROBE_CACHE_LOCK:
        _PROBE_CACHE = (time.monotonic(), sample)
    return copy.deepcopy(sample)
