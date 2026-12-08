"""Runtime pressure admission and bounded fair drain accounting."""

from __future__ import annotations

import shutil
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from triade.core.resource_governor import RAM_CRITICAL_GB, RAM_DEGRADED_GB
from triade.runtime.resource_ledger import ResourceLedger


@dataclass(frozen=True, slots=True)
class PressureSnapshot:
    state: str
    reasons: tuple[str, ...]
    memory_available_mb: float | None
    disk_free_mb: float
    temperature_c: float | None
    battery_percent: float | None = None
    ac_connected: bool | None = None


class RuntimeBackpressure:
    # Trabajo SQLite local, pequeño e idempotente que mantiene cerrado el
    # circuito aun cuando se agotó el presupuesto de inferencia/investigación.
    # No incluye generación de evidencia: esa sí consume modelo y espera cuota.
    ESSENTIAL_LOCAL_TASKS = frozenset(
        {
            "pulse_check",
            "encrypted_backup",
            "learning_candidate_generation",
            "learning_candidate_deduplication",
            "neural_learning_distribution",
            "neuron_education_cycle",
        }
    )

    def __init__(
        self,
        ledger: ResourceLedger,
        *,
        disk_path: str | Path = ".",
        probe: Callable[[], PressureSnapshot] | None = None,
        physical_probe: Callable[[], dict[str, Any]] | None = None,
        use_shared_physical_probe: bool = False,
    ) -> None:
        self.ledger = ledger
        self.disk_path = Path(disk_path)
        self.probe = probe
        self.physical_probe = physical_probe
        self.use_shared_physical_probe = use_shared_physical_probe
        self.last_snapshot: PressureSnapshot | None = None

    def snapshot(self) -> PressureSnapshot:
        if self.probe:
            return self.probe()
        free_mb = shutil.disk_usage(self.disk_path).free / 1024**2
        reasons: list[str] = []
        state = "normal"
        if free_mb < 512:
            state, reasons = "critical", ["disk_critical"]
        elif free_mb < 2048:
            state, reasons = "degraded", ["disk_low"]
        ledger_mode = self.ledger.policy()["mode"]
        if ledger_mode == "observe_only":
            reasons.append("daily_budget_exhausted")
            if state != "critical":
                state = "observe_only"
        ram_mb = None
        temperature = None
        battery = None
        ac = None
        if self.physical_probe is not None or self.use_shared_physical_probe:
            try:
                if self.physical_probe is not None:
                    sample = self.physical_probe()
                else:
                    # Resolve in the calling process, not in serialized worker state.
                    from triade.core.resource_probe import build_resource_probe

                    sample = build_resource_probe()
                ram_gb = sample.get("memory", {}).get("available_gb")
                total_gb = sample.get("memory", {}).get("total_gb")
                power = sample.get("power", {})
                thermal = sample.get("thermal", {})
                battery = power.get("battery_percent")
                ac = power.get("ac_connected")
                temperature = thermal.get("temperature_celsius")
                thermal_status = thermal.get("thermal_status")
                critical = []
                degraded = []
                if (
                    isinstance(ram_gb, (int, float))
                    and isinstance(total_gb, (int, float))
                    and total_gb > 0
                ):
                    ram_mb = ram_gb * 1024
                    if ram_gb <= RAM_CRITICAL_GB:
                        critical.append("memory_critical")
                    elif ram_gb < RAM_DEGRADED_GB:
                        degraded.append("memory_low")
                if isinstance(battery, (int, float)) and ac is not True:
                    if battery < 15:
                        critical.append("battery_critical")
                    elif battery < 25:
                        degraded.append("battery_low")
                if thermal_status == "critical":
                    critical.append("thermal_critical")
                elif thermal_status == "high":
                    degraded.append("thermal_high")
                reasons.extend(critical + degraded)
                if critical:
                    state = "critical"
                elif degraded and state == "normal":
                    state = "degraded"
            except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
                reasons.append("physical_probe_unavailable")
        return PressureSnapshot(
            state, tuple(reasons), ram_mb, free_mb, temperature, battery, ac
        )

    def allows(self, task_type: str, *, effectful: bool) -> bool:
        pressure = self.snapshot()
        self.last_snapshot = pressure
        if pressure.state == "critical":
            if any(
                reason in pressure.reasons
                for reason in (
                    "memory_critical",
                    "battery_critical",
                    "thermal_critical",
                )
            ):
                return task_type == "pulse_check" and not effectful
            return task_type in {"pulse_check", "encrypted_backup"} and not effectful
        if pressure.state == "observe_only":
            if effectful and any(
                reason in pressure.reasons
                for reason in ("disk_low", "memory_low", "battery_low", "thermal_high")
            ):
                return False
            return task_type in self.ESSENTIAL_LOCAL_TASKS
        return not (pressure.state == "degraded" and effectful)


class AdaptiveRest:
    """Bounded dispatch rest with two healthy cycles before full recovery."""

    def __init__(self, base_interval: float) -> None:
        self.base_interval = max(0.001, base_interval)
        self.state = "normal"
        self.healthy_samples = 0
        self.interval_seconds = self.base_interval
        self.next_check_at = 0.0

    def observe(self, pressure: PressureSnapshot, now: float) -> None:
        if pressure.state != "normal":
            self.state = pressure.state
            self.healthy_samples = 0
        elif self.state != "normal":
            self.healthy_samples += 1
            self.state = "normal" if self.healthy_samples >= 2 else "recovering"
        minimum = {
            "critical": 60.0,
            "observe_only": 45.0,
            "degraded": 30.0,
            "recovering": 30.0,
        }.get(self.state, 0.0)
        self.interval_seconds = max(self.base_interval, minimum)
        self.next_check_at = now + self.interval_seconds

    def remaining(self, now: float) -> float:
        if self.state == "normal":
            return 0.0
        return max(0.0, self.next_check_at - now)

    def report(self, now: float) -> dict[str, object]:
        return {
            "state": self.state,
            "healthy_samples": self.healthy_samples,
            "interval_seconds": self.interval_seconds,
            "remaining_seconds": round(self.remaining(now), 3),
            "event_dispatch_allowed": self.state == "normal",
        }


class QueueDrainBudget:
    def __init__(self, *, max_tasks: int, max_seconds: float, per_type: int) -> None:
        self.max_tasks = max(1, max_tasks)
        self.max_seconds = max(0.01, max_seconds)
        self.per_type = max(1, per_type)
        self.started = time.monotonic()
        self.total = 0
        self.by_type: Counter[str] = Counter()

    @property
    def exhausted(self) -> bool:
        return (
            self.total >= self.max_tasks
            or time.monotonic() - self.started >= self.max_seconds
        )

    @property
    def excluded_types(self) -> set[str]:
        return {name for name, count in self.by_type.items() if count >= self.per_type}

    def record(self, task_type: str) -> None:
        self.total += 1
        self.by_type[task_type] += 1
