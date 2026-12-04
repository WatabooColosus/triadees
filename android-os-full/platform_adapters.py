"""Scoped platform adapters for isolated host and Android Runner probes.

Only platform discovery and legacy service health are adapted; the original
cognitive modules, Safety and persistence retain their behavior.
"""

import os
import platform
import shutil
import struct
import sys
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass

from triade.federation.edge_router import EdgeRouter
from triade.hypothalamus.senses import SystemSenses
from triade.models.hardware_profile import HardwareProfile, HardwareProfiler
from triade.models.ollama_client import OllamaClient


@dataclass(frozen=True)
class PlatformTelemetry:
    source: str
    cpu_count: int
    ram_total_bytes: int
    ram_available_bytes: int
    disk_total_bytes: int
    disk_free_bytes: int
    machine: str
    os_name: str

    def __post_init__(self):
        if (
            self.cpu_count < 1
            or not 0 <= self.ram_available_bytes <= self.ram_total_bytes
            or not 0 <= self.disk_free_bytes <= self.disk_total_bytes
            or self.ram_total_bytes <= 0
            or self.disk_total_bytes <= 0
        ):
            raise ValueError("invalid platform telemetry")

    @classmethod
    def capture_host(cls):
        import psutil

        memory = psutil.virtual_memory()
        disk = shutil.disk_usage(".")
        return cls(
            source="ci_host_not_android",
            cpu_count=os.cpu_count() or 1,
            ram_total_bytes=memory.total,
            ram_available_bytes=memory.available,
            disk_total_bytes=disk.total,
            disk_free_bytes=disk.free,
            machine=platform.machine(),
            os_name=platform.system(),
        )

    def hardware_profile(self, profiler):
        total = round(self.ram_total_bytes / 1024**3, 2)
        available = round(self.ram_available_bytes / 1024**3, 2)
        tier = profiler._tier(
            cpu_count=self.cpu_count,
            ram_total_gb=total,
            ram_available_gb=available,
            gpus=[],
        )
        return HardwareProfile(
            cpu_count=self.cpu_count,
            ram_total_gb=total,
            ram_available_gb=available,
            tier=tier,
            notes=[
                "telemetry_source=" + self.source,
                "GPU and NPU acceleration not certified",
                "desktop command discovery disabled",
            ],
            os_name=self.os_name,
            machine=self.machine,
            architecture=f"{struct.calcsize('P') * 8}bit",
            disk_total_gb=round(self.disk_total_bytes / 1024**3, 2),
            disk_free_gb=round(self.disk_free_bytes / 1024**3, 2),
            python_version=sys.version.split()[0],
            capability_status="unknown",
            compatibility_notes=["native hardware certification pending"],
        )


@contextmanager
def host_platform_adapters(telemetry, observed):
    """Use adapters only in an isolated certification process."""
    from unittest.mock import patch

    if os.environ.get("TRIADE_RUNTIME_SCOPE") != "test":
        raise RuntimeError("host platform adapters require test scope")
    if telemetry.source == "android_java":
        if not hasattr(sys, "getandroidapilevel"):
            raise RuntimeError("Android telemetry rejected on non-Android runtime")
    elif telemetry.source != "ci_host_not_android":
        raise ValueError("unsupported telemetry source")

    def detect(profiler):
        observed.append("hardware_profile")
        return telemetry.hardware_profile(profiler)

    def legacy_health(client):
        observed.append("legacy_ollama_health_disabled")
        return {
            "ok": False,
            "base_url": client.base_url,
            "models": [],
            "error": "legacy Ollama service disabled in embedded profile",
        }

    def unsupported_gpu(_senses):
        observed.append("desktop_gpu_sensor_disabled")
        # The original snapshot catches RuntimeError and records failed
        # sensor names, rather than marking fabricated zero values healthy.
        raise RuntimeError("desktop NVIDIA sensor unavailable in embedded profile")

    def local_platform(*_args, **_kwargs):
        observed.append("local_platform_identity")
        info = os.uname()
        return f"{info.sysname}-{info.release}-{info.machine}"

    def local_edge(_router, task, text, max_chars=2500):
        observed.append("federation_disabled")
        return False, "embedded_local_only"

    with ExitStack() as stack:
        stack.enter_context(patch.object(platform, "platform", local_platform))
        stack.enter_context(
            patch.object(EdgeRouter, "should_route_to_edge", local_edge)
        )
        stack.enter_context(patch.object(HardwareProfiler, "detect", detect))
        stack.enter_context(patch.object(OllamaClient, "health", legacy_health))
        stack.enter_context(
            patch.object(SystemSenses, "_query_nvidia_smi", unsupported_gpu)
        )
        yield
