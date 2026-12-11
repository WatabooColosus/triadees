"""F1.6.3b2b1: one real transport measurement, isolated instrumentation only."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_model_curriculum_probe import measure
from f1_neuron_curriculum_probe import digest, specimen, teach
from pv29_metabolic_owner import MetabolicOwner


def probe(cache, host):
    with TemporaryDirectory(prefix="f1-native-education-", dir=str(cache)) as folder:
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
        features = specimen(root / "held-out", "wrong_generation", later=True)
        if int(host.getCalls()) != 0:
            raise ValueError("fresh instrumentation transport required")
        owner = MetabolicOwner(root / "recovery.json", int(host.elapsedMillis()))
        try:
            report = measure(host, owner, features, "assisted", rule)
            calls = int(host.getCalls())
            if (
                report["status"] != "MEASURED"
                or calls != 1
                or report["lesson_sha256"] != digest(rule)
                or owner.snapshot(int(host.elapsedMillis()))["status"] != "REST"
            ):
                return json.dumps(
                    {
                        "status": "NOT_VERIFIED",
                        "report": report,
                        "transport_calls": calls,
                    }
                )
            return json.dumps(
                {
                    "status": "MEASURED",
                    "scope": "isolated_android_cpu_assisted_case",
                    "report": report,
                    "expected": False,
                    "correct": report["observed"] is False,
                    "transport_calls": calls,
                    "physical_device_verified": False,
                    "learning_demonstrated": False,
                    "promotion_allowed": False,
                    "production": False,
                },
                sort_keys=True,
            )
        finally:
            owner.close()
