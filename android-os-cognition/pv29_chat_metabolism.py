"""Lazy Qwen-cycle admission for the experimental authenticated chat path."""

import json
from math import isfinite

from pv29_metabolic_owner import open_owner


class MetabolicTrace:
    """Bounded endpoint observations; not a measurement of native peak memory."""

    def __init__(self, model):
        self.model = model
        self.failure_reason = None
        self.samples = []

    def sample(self, host):
        reading = json.loads(str(host.readResources()))
        if isinstance(reading, dict) and len(self.samples) < 24:
            sample = {}
            for key in ("ramMiB", "processPssMiB"):
                value = reading.get(key)
                if type(value) in (int, float) and isfinite(value) and value >= 0:
                    sample[key] = value
            if sample:
                self.samples.append(sample)
        return reading

    def fail(self, exc):
        code = str(exc) if type(exc) is RuntimeError else ""
        allowed = {
            "metabolic_authority",
            "metabolic_recovery",
            "metabolic_pressure",
            "metabolic_revoked",
            "metabolic_resource_or_call_budget",
            "metabolic_turn_closed",
            "semantic_budget",
        }
        self.failure_reason = code if code in allowed else type(exc).__name__

    def evidence(self):
        ram = [s["ramMiB"] for s in self.samples if "ramMiB" in s]
        pss = [s["processPssMiB"] for s in self.samples if "processPssMiB" in s]
        return {
            "model": self.model,
            "sample_count": len(self.samples),
            "initial_available_mib": ram[0] if ram else None,
            "minimum_observed_available_mib": min(ram) if ram else None,
            "observed_ram_drop_mib": max(0, ram[0] - min(ram)) if ram else None,
            "initial_process_pss_mib": pss[0] if pss else None,
            "maximum_observed_process_pss_mib": max(pss) if pss else None,
            "native_peak_measured": False,
            "failure_reason": self.failure_reason,
        }


class ChatMetabolicTurn:
    def __init__(self, host, transport, *, interactive=False):
        self.host = host
        self.transport = transport
        self.owner = None
        self.reserved = False
        self.scope = False
        self.calls = 0
        self.failed = False
        self.closed = False
        self.accepted = False
        self.trace = MetabolicTrace("qwen")
        self.interactive = interactive is True

    def generate(self, system, prompt, limit):
        if self.closed or self.failed:
            raise RuntimeError("metabolic_turn_closed")
        try:
            if self.host.metabolicPermit() is not True:
                raise RuntimeError("metabolic_authority")
            if not self.reserved:
                self.owner = open_owner(
                    str(self.host.restLedgerPath()), int(self.host.elapsedMillis())
                )
                if not self.owner.reserve(
                    int(self.host.elapsedMillis()),
                    self.trace.sample(self.host),
                    permitted=self.host.metabolicPermit() is True,
                    foreground_pending=False,
                    interactive=self.interactive,
                ):
                    raise RuntimeError("metabolic_recovery")
                self.reserved = True
                self.host.beginModelScope()
                self.scope = True
            reading = self.trace.sample(self.host)
            if (
                not self.owner.healthy(
                    reading, active=True, interactive=self.interactive
                )
                or self.host.metabolicPermit() is not True
                or self.calls >= 3
            ):
                raise RuntimeError("metabolic_resource_or_call_budget")
            self.calls += 1
            raw = str(self.transport.generate(system, prompt, limit))
            if self.host.metabolicPermit() is not True:
                raise RuntimeError("metabolic_revoked")
            if not self.owner.healthy(
                self.trace.sample(self.host), active=True, interactive=self.interactive
            ):
                raise RuntimeError("metabolic_pressure")
            return raw
        except BaseException as exc:
            self.trace.fail(exc)
            self.failed = True
            raise

    def finish(self, successful):
        if self.closed:
            return self.accepted
        self.closed = True
        if not self.reserved:
            self.accepted = successful is True and not self.failed
            return self.accepted
        success = False
        try:
            if self.scope:
                self.host.endModelScope()
                self.scope = False
            success = (
                successful is True
                and not self.failed
                and self.host.metabolicPermit() is True
                and self.owner.healthy(
                    self.trace.sample(self.host),
                    active=True,
                    interactive=self.interactive,
                )
            )
        finally:
            if not success and self.trace.failure_reason is None and successful:
                self.trace.failure_reason = "metabolic_final_check"
            self.owner.finish(int(self.host.elapsedMillis()), successful=success)
        self.accepted = success
        return self.accepted
