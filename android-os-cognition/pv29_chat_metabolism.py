"""Sequential Nomic and Qwen admission for the experimental chat path."""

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
        self.semantic_calls = 0
        self.accepted = False
        self.failed = False
        self.closed = False

    def _reserve(self):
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

    def _check_resources(self):
        if self.host.metabolicPermit() is not True:
            raise RuntimeError("metabolic_revoked")
        if not self.owner.healthy(json.loads(str(self.host.readResources()))):
            raise RuntimeError("metabolic_pressure")

    def nomicVector(self, role, text):
        """Only a single query embedding before the Qwen scope is opened."""
        if self.closed or self.failed:
            raise RuntimeError("metabolic_turn_closed")
        try:
            if role != "query" or self.semantic_calls or self.scope or self.calls:
                raise RuntimeError("semantic_sequence")
            self._reserve()
            self._check_resources()
            self.semantic_calls += 1
            raw = str(self.transport.nomicVector(role, text))
            self._check_resources()
            from semantic_memory import MODEL_SHA, unit

            result = json.loads(raw)
            if (
                result.get("status") != "PASS"
                or result.get("model_sha256") != MODEL_SHA
            ):
                raise RuntimeError("semantic_result_unverified")
            unit(result.get("vector"))
            return raw
        except BaseException:
            self.failed = True
            raise

    def generate(self, system, prompt, limit):
        if self.closed or self.failed:
            raise RuntimeError("metabolic_turn_closed")
        try:
            self._reserve()
            self._check_resources()
            if not self.scope:
                self.host.beginModelScope()
                self.scope = True
            reading = json.loads(str(self.host.readResources()))
            if (
                not self.owner.healthy(reading)
                or self.host.metabolicPermit() is not True
                or self.calls >= 3
            ):
                raise RuntimeError("metabolic_resource_or_call_budget")
            self.calls += 1
            raw = str(self.transport.generate(system, prompt, limit))
            self._check_resources()
            return raw
        except BaseException:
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
                and self.owner.healthy(json.loads(str(self.host.readResources())))
            )
        finally:
            self.owner.finish(int(self.host.elapsedMillis()), successful=success)
        self.accepted = success
        return self.accepted
