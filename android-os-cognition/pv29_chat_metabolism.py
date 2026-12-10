"""Lazy Qwen-cycle admission for the experimental authenticated chat path."""

import json

from pv29_metabolic_owner import open_owner


class ChatMetabolicTurn:
    def __init__(self, host, transport):
        self.host = host
        self.transport = transport
        self.owner = None
        self.reserved = False
        self.scope = False
        self.calls = 0
        self.failed = False
        self.closed = False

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
                    json.loads(str(self.host.readResources())),
                    permitted=self.host.metabolicPermit() is True,
                    foreground_pending=False,
                ):
                    raise RuntimeError("metabolic_recovery")
                self.reserved = True
                self.host.beginModelScope()
                self.scope = True
            reading = json.loads(str(self.host.readResources()))
            if (
                not self.owner.healthy(reading, active=True)
                or self.host.metabolicPermit() is not True
                or self.calls >= 3
            ):
                raise RuntimeError("metabolic_resource_or_call_budget")
            self.calls += 1
            raw = str(self.transport.generate(system, prompt, limit))
            if self.host.metabolicPermit() is not True:
                raise RuntimeError("metabolic_revoked")
            if not self.owner.healthy(
                json.loads(str(self.host.readResources())), active=True
            ):
                raise RuntimeError("metabolic_pressure")
            return raw
        except BaseException:
            self.failed = True
            raise

    def finish(self, successful):
        if self.closed:
            return not self.failed
        self.closed = True
        if not self.reserved:
            return not self.failed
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
                    json.loads(str(self.host.readResources())), active=True
                )
            )
        finally:
            self.owner.finish(int(self.host.elapsedMillis()), successful=success)
        return success
