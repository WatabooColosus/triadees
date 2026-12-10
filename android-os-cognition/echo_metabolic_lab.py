"""Cooperative education admission for an isolated host laboratory.

Maintenance admission is a necessary resource floor, not an inference permit.
This module has no native entry point, scheduler registration or production
authorization. Host callbacks are test dependencies, not authenticated objects.
"""

from threading import Lock

from echo_inference_lab import measure_echo_case
from mobile_governor import admission

from triade.constitution.autonomy import AutonomyClass, authorize_task


class EchoMetabolicLab:
    def __init__(
        self,
        provider,
        *,
        permitted,
        foreground_pending,
        read_resources,
        minimum_ram_mib=3072,
    ):
        if minimum_ram_mib not in (2048, 3072):
            raise ValueError("unsupported education memory profile")
        self._minimum_ram_mib = minimum_ram_mib
        self._provider = provider
        self._permitted = permitted
        self._foreground_pending = foreground_pending
        self._read_resources = read_resources
        self._gate = Lock()

    def _check(self):
        decision = authorize_task("neuron_education_cycle")
        if (
            not decision.allowed
            or decision.autonomy_class is not AutonomyClass.AUTO_EXPERIMENTAL
        ):
            return "constitution"
        try:
            if self._permitted() is not True:
                return "permit"
            if self._foreground_pending() is not False:
                return "foreground"
            reading = self._read_resources()
            age = reading.get("ageMillis") if isinstance(reading, dict) else None
            if type(age) is not int or not 0 <= age <= 5000:
                return "telemetry"
            if admission(reading)["status"] != "PASS":
                return "resources"
            # Conservative additional lab limits, not calibrated device limits.
            if (
                reading["ramMiB"] < self._minimum_ram_mib
                or reading["thermal"] != 0
                or (reading["batteryPercent"] < 50 and not reading["charging"])
            ):
                return "education_resource_floor"
            if self._permitted() is not True:
                return "permit"
            if self._foreground_pending() is not False:
                return "foreground"
        except Exception:  # noqa: BLE001 - foreign host boundary fails closed
            return "host_unavailable"
        return None

    def step(self, case_id, *, phase):
        base = {
            "scope": "isolated_echo_metabolic_lab",
            "native_execution_attested": False,
            "execution_authorized": False,
            "production_activated": False,
            "learning_demonstrated": False,
        }
        if not self._gate.acquire(blocking=False):
            return {**base, "status": "DEFERRED", "reason": "busy"}
        try:
            reason = self._check()
            if reason is not None:
                return {**base, "status": "DEFERRED", "reason": reason}
            # Exactly one generation; no writes and no retry. Cannot interrupt
            # a running JNI call; discard its output if admission is lost.
            result = measure_echo_case(self._provider, case_id, phase=phase)
            reason = self._check()
            if reason is not None:
                return {**base, "status": "DISCARDED", "reason": reason}
            return {
                **base,
                "status": "MEASURED" if result["status"] == "scored" else "FAILED",
                "report": result,
            }
        finally:
            self._gate.release()
