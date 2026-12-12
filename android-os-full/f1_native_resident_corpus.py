"""CI-only native evaluation of a frozen independently generated corpus."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from echo_metabolic_lab import EchoMetabolicLab
from f1_resident_corpus_review import digest, system_for, validate
from f1_resident_corpus_source import PLAN
from pv29_metabolic_owner import MetabolicOwner
from pv31_native_capture import Capture
from triade.models.android_native_provider import MODEL, AndroidNativeProvider

from triade.core.central import Central
from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.core.safety import Safety


class ResidentCorpusSession:
    def __init__(self, cache, now_ms):
        self.plan = validate(PLAN)
        self.folder = TemporaryDirectory(dir=Path(str(cache)).resolve(strict=True))
        self.owner = MetabolicOwner(
            Path(self.folder.name) / "recovery.json", int(now_ms)
        )
        self.index = 0
        self.previous_finish = None

    def manifest_json(self):
        return json.dumps(self.plan, sort_keys=True)

    def step_json(self, host, index):
        return json.dumps(self._step(host, int(index)), sort_keys=True)

    def _step(self, host, index):
        base = {"status": "BLOCKED", "transport_calls": 0}
        if index != self.index or int(host.getCalls()) != 0:
            return {**base, "reason": "sequence"}
        capture = Capture(host)
        provider = AndroidNativeProvider(capture.generate)
        lab = EchoMetabolicLab(
            provider,
            permitted=lambda: host.allowed() and host.modelPresent(),
            foreground_pending=host.foregroundPending,
            read_resources=lambda: json.loads(str(host.readResources())),
            minimum_ram_mib=2048,
        )
        reason = lab._check()
        if reason is not None:
            return {**base, "reason": reason}
        step = self.plan["steps"][index]
        packet = InputPacket(
            "Evaluar evidencia de mantenimiento en un laboratorio aislado.",
            source="trusted_education_lab",
            context={
                "case_id": step["case_id"],
                "phase": step["phase"],
                "contract_sha256": self.plan["contract_sha256"],
                "context_sha256": step["context_sha256"],
            },
        )
        signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", "low")
        memory = MemoryPacket(packet.run_id)
        crystal = Crystal().regulate(signals, memory)
        plan = Central(model_client=None).plan(packet, signals, memory, crystal)
        safety = Safety().review(signals, plan, crystal, memory)
        if (
            plan.run_id != packet.run_id
            or safety.run_id != packet.run_id
            or plan.tools
            or safety.status != "approved"
            or safety.human_approval_required
        ):
            return {**base, "reason": "central_safety"}
        start = int(host.elapsedMillis())
        if not self.owner.reserve(
            start,
            json.loads(str(host.readResources())),
            permitted=host.allowed(),
            foreground_pending=host.foregroundPending(),
        ):
            return {**base, "reason": "shared_recovery"}
        successful = False
        try:
            if lab._check() is not None:
                return {**base, "reason": "authority_changed"}
            system = system_for(step)
            response = provider.generate(
                MODEL,
                step["prompt"],
                system=system,
                options={"num_predict": 8, "temperature": 0},
            )
            successful = (
                response.ok
                and int(host.getCalls()) == 1
                and capture.call is not None
                and lab._check() is None
            )
        finally:
            finish = int(host.elapsedMillis())
            self.owner.finish(finish, successful=successful)
        if not successful:
            return {
                **base,
                "reason": "native_not_verified",
                "transport_calls": int(host.getCalls()),
            }
        if self.previous_finish is not None and start - self.previous_finish < 15000:
            raise ValueError("recovery floor")
        if self.owner.snapshot(finish)["status"] != "REST":
            raise ValueError("recovery state")
        self.previous_finish = finish
        self.index += 1
        observed = {"si": True, "sí": True, "no": False}.get(
            response.text.strip().casefold()
        )
        return {
            "status": "MEASURED",
            "transport_calls": 1,
            "record": {
                "index": index,
                "case_id": step["case_id"],
                "phase": step["phase"],
                "contract_sha256": self.plan["contract_sha256"],
                "context_sha256": step["context_sha256"],
                "system_sha256": digest(system),
                "prompt_sha256": digest(step["prompt"]),
                "storage_id": (
                    self.plan["storage_id"] if step["phase"] == "assisted" else None
                ),
                "central_run_id": packet.run_id,
                "safety": safety.status,
                "start_ms": start,
                "finish_ms": finish,
                "recovery_status": "REST",
                "transport_calls": 1,
                "native_call": capture.call,
                "observed": observed,
            },
        }

    def close(self):
        try:
            self.owner.close()
        finally:
            self.folder.cleanup()
