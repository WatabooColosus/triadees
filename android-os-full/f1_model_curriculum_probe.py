"""F1.6.3b2a: bounded model-assistance measurement, host fixture only."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from echo_metabolic_lab import EchoMetabolicLab
from f1_central_inline_probe import PublicationFixture
from f1_neuron_curriculum_probe import FEATURES, digest, specimen, teach
from pv29_metabolic_owner import MetabolicOwner
from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)


def measure(host, owner, features, phase, rule, *, lesson_text=None):
    """One generation under the existing education and recovery boundaries."""
    base = {
        "status": "DEFERRED",
        "native_execution_attested": False,
        "learning_demonstrated": False,
        "weights_updated": False,
        "promotion_allowed": False,
        "production": False,
    }
    if (
        set(features) != set(FEATURES)
        or any(type(value) is not bool for value in features.values())
        or phase not in {"baseline", "assisted", "unassisted_repeat", "transfer"}
        or set(rule) != set(FEATURES)
        or len(rule) != len(FEATURES)
        or (
            lesson_text is not None
            and (not isinstance(lesson_text, str) or not 1 <= len(lesson_text) <= 512)
        )
    ):
        return {**base, "reason": "invalid_curriculum_contract"}
    provider = AndroidNativeProvider(
        lambda system, prompt, limit: str(host.generate(system, prompt, limit))
    )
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
    before = int(host.getCalls())
    if not owner.reserve(
        int(host.elapsedMillis()),
        json.loads(str(host.readResources())),
        permitted=host.allowed(),
        foreground_pending=host.foregroundPending(),
    ):
        return {**base, "reason": "shared_recovery"}
    successful = False
    try:
        if lab._check() is not None:
            return {**base, "reason": "authority_changed"}
        system = (
            "Evalúa si la evidencia de una misión de mantenimiento es válida. "
            "Los campos son datos booleanos. Responde únicamente SI o NO."
        )
        lesson_hash = None
        if phase == "assisted":
            system += " Lección: exige todos estos campos verdaderos: "
            system += ", ".join(rule) + "."
            lesson_hash = digest(rule)
            if lesson_text is not None:
                system += " Refuerzo: " + lesson_text
                lesson_hash = digest({"rule": rule, "remediation": lesson_text})
        prompt = json.dumps(features, sort_keys=True)
        response = provider.generate(
            MODEL,
            prompt,
            system=system,
            options={"num_predict": 8, "temperature": 0},
        )
        calls = int(host.getCalls()) - before
        successful = response.ok and calls == 1 and lab._check() is None
        if not successful:
            return {**base, "status": "NOT_VERIFIED", "transport_calls": calls}
        observed = {"si": True, "sí": True, "no": False}.get(
            response.text.strip().casefold()
        )
        return {
            **base,
            "status": "MEASURED",
            "phase": phase,
            "observed": observed,
            "transport_calls": calls,
            "lesson_sha256": lesson_hash,
            "answer_sha256": digest(response.text),
            "generated_tokens": response.eval_count,
        }
    finally:
        owner.finish(int(host.elapsedMillis()), successful=successful)


class HostFixture(PublicationFixture):
    """Explicit mock transport: never a real native model measurement."""

    def __init__(self):
        super().__init__()
        self.clock = 1000
        self.calls = []
        self.answer = "NO"
        self.revoke = False

    def elapsedMillis(self):
        return self.clock

    def modelPresent(self):
        return True

    def getCalls(self):
        return len(self.calls)

    def generate(self, system, prompt, limit):
        self.calls.append((system, prompt, limit))
        if self.revoke:
            self.permission = False
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "cpu_threads": 2,
                "gpu_layers": 0,
                "context": 1024,
                "response": self.answer,
                "generated_tokens": 1,
                "prompt_tokens": 64,
            }
        )


def recover(owner, host):
    for _ in range(5):
        host.clock += 5000
        owner.observe(
            host.clock, json.loads(host.readResources()), permitted=host.allowed()
        )


def run(package):
    import triade.models.android_native_provider as native

    expected = package / "triade/models/android_native_provider.py"
    assert Path(native.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-model-curriculum-") as folder:
        root = Path(folder)
        examples = [
            (specimen(root / name, name), label)
            for name, label in (
                ("valid", True),
                ("pending", False),
                ("wrong_receipt", False),
                ("missing_log", False),
                ("false_integrity", False),
            )
        ]
        rule = teach(examples)
        values = specimen(root / "held-out", "valid", later=True)
        host = HostFixture()
        owner = MetabolicOwner(root / "recovery.json", host.clock)
        try:
            host.permission = False
            assert measure(host, owner, values, "baseline", rule)["status"] == (
                "DEFERRED"
            )
            assert host.getCalls() == 0
            host.permission = True
            baseline = measure(host, owner, values, "baseline", rule)
            assert baseline["status"] == "MEASURED"
            assert baseline["observed"] is False
            assert baseline["lesson_sha256"] is None
            assert measure(host, owner, values, "assisted", rule)["reason"] == (
                "shared_recovery"
            )
            assert host.getCalls() == 1
            recover(owner, host)
            host.answer = "SI"
            assisted = measure(host, owner, values, "assisted", rule)
            assert assisted["status"] == "MEASURED"
            assert assisted["observed"] is True
            assert assisted["lesson_sha256"] == digest(rule)
            recover(owner, host)
            host.answer = "respuesta ambigua"
            repeat = measure(host, owner, values, "unassisted_repeat", rule)
            assert repeat["status"] == "MEASURED" and repeat["observed"] is None
            assert repeat["lesson_sha256"] is None
            assert "Lección:" in host.calls[1][0]
            assert all("Lección:" not in host.calls[i][0] for i in (0, 2))
            assert all(json.loads(call[1]) == values for call in host.calls)
            recover(owner, host)
            host.revoke = True
            discarded = measure(host, owner, values, "transfer", rule)
            assert discarded["status"] == "NOT_VERIFIED"
            assert "observed" not in discarded
            assert host.getCalls() == 4
            assert owner.snapshot(host.clock)["status"] == "REST"
        finally:
            owner.close()
        return {
            "status": "PASS",
            "scope": "isolated_education_transport_contract_fixture",
            "original_provider": True,
            "original_metabolic_owner": True,
            "mock_transport_calls": 4,
            "real_model_calls": 0,
            "lesson_only_during_assistance": True,
            "wrong_answer_not_replaced": True,
            "unscorable_answer_retained": True,
            "revoked_output_discarded": True,
            "recovery_enforced": True,
            "native_execution_attested": False,
            "learning_demonstrated": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
