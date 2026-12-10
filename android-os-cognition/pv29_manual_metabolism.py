"""Govern explicit model diagnostics without changing model-free operations."""

import json

from mobile_governor import MANUAL_START_RAM_MIB, inference_resources
from pv29_chat_metabolism import ChatMetabolicTurn, MetabolicTrace
from pv29_metabolic_owner import open_owner

COMMANDS = frozenset(
    {"model.test", "lab.nomic", "memory.auto", "memory.index", "memory.search"}
)


class SemanticTurn:
    def __init__(self, host, transport, *, interactive=False):
        self.host = host
        self.transport = transport
        self.owner = None
        self.reserved = False
        self.failed = False
        self.calls = 0
        self.closed = False
        self.trace = MetabolicTrace("nomic")
        self.interactive = interactive is True

    def metabolicSensors(self):
        return self.transport.metabolicSensors()

    def _check(self):
        if self.host.metabolicPermit() is not True:
            raise RuntimeError("metabolic_authority")

    def _invoke(self, method, *args):
        try:
            self._check()
            if self.closed or self.failed or self.calls >= 8:
                raise RuntimeError("semantic_budget")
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
            if not self.owner.healthy(
                self.trace.sample(self.host), active=True, interactive=self.interactive
            ):
                raise RuntimeError("metabolic_pressure")
            self._check()
            self.calls += 1
            raw = str(method(*args))
            self._check()
            if not self.owner.healthy(
                self.trace.sample(self.host), active=True, interactive=self.interactive
            ):
                raise RuntimeError("metabolic_pressure")
            if json.loads(raw).get("status") != "PASS":
                self.failed = True
            return raw
        except BaseException as exc:
            self.trace.fail(exc)
            self.failed = True
            raise

    def nomicVector(self, role, text):
        return self._invoke(self.transport.nomicVector, role, text)

    def nomicProbe(self):
        return self._invoke(self.transport.nomicProbe)

    def finish(self, successful):
        if self.closed:
            return False
        self.closed = True
        accepted = False
        try:
            accepted = (
                successful is True
                and not self.failed
                and self.host.metabolicPermit() is True
            )
        finally:
            if self.reserved:
                self.owner.finish(int(self.host.elapsedMillis()), successful=accepted)
                self.reserved = False
        return accepted


def dispatch(root, token, op, raw, transport, host):
    from local_profiles import _owner
    from local_profiles import dispatch as local_dispatch

    if op != "localDiagnostic":
        raise ValueError("diagnostic operation required")
    command = json.loads(str(raw)).get("command")
    if command not in COMMANDS:
        return local_dispatch(root, token, op, raw, transport)
    _owner(root, token)
    if host is None or host.metabolicPermit() is not True:
        return json.dumps({"status": "BLOCKED", "reason": "metabolic_authority"})
    reading = json.loads(str(host.readResources()))
    resource_reason = inference_resources(reading, minimum_ram_mib=MANUAL_START_RAM_MIB)
    if resource_reason is not None:
        return json.dumps(
            {
                "status": "BLOCKED",
                "reason": resource_reason,
                "required_ram_mib": MANUAL_START_RAM_MIB,
                "available_ram_mib": reading.get("ramMiB"),
            }
        )
    turn = (
        ChatMetabolicTurn(host, transport, interactive=True)
        if command == "model.test"
        else SemanticTurn(host, transport, interactive=True)
    )
    accepted = False
    result = {}
    try:
        result = json.loads(local_dispatch(root, token, op, raw, turn))
        accepted = result.get("status") == "PASS"
    except RuntimeError as exc:
        reason = str(exc)
        if reason not in {
            "metabolic_recovery",
            "metabolic_pressure",
            "metabolic_authority",
            "metabolic_revoked",
            "semantic_budget",
            "metabolic_resource_or_call_budget",
        }:
            raise
        result = {"status": "BLOCKED", "reason": reason}
    finally:
        accepted = turn.finish(accepted)
    if not accepted:
        reason = turn.trace.failure_reason or result.get("reason")
        if reason not in {
            "metabolic_recovery",
            "metabolic_pressure",
            "metabolic_authority",
            "metabolic_revoked",
            "semantic_budget",
            "metabolic_resource_or_call_budget",
            "unexpected_answer",
            "resource_or_inference_guard",
            "native_transport_unavailable",
            "native transport reported failure",
            "native model identity mismatch",
            "native runtime resource contract mismatch",
            "native response invalid",
            "metabolic_final_check",
        }:
            reason = "metabolic_diagnostic"
        return json.dumps(
            {
                "status": "BLOCKED",
                "reason": reason,
                "metabolic_trace": turn.trace.evidence(),
            }
        )
    return json.dumps({**result, "metabolic_trace": turn.trace.evidence()})


def resident_step(root, token, transport, host):
    """One automatic embedding, sharing the durable owner with chat inference."""
    from semantic_memory import resident_step_json

    if host.metabolicPermit() is not True:
        return json.dumps({"status": "PAUSED", "reason": "metabolic_authority"})
    turn = SemanticTurn(host, transport)
    accepted = False
    try:
        result = json.loads(resident_step_json(root, token, turn, host))
        accepted = result.get("status") == "PASS"
    finally:
        accepted = turn.finish(accepted)
    if not accepted and turn.calls:
        return json.dumps({"status": "BLOCKED", "reason": "metabolic_resident_step"})
    return json.dumps(result)
