"""CI-only sequential educational cohort with a single metabolic owner."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_education_cohort_capture import capture_step
from f1_education_cohort_review import contract
from f1_neuron_curriculum_probe import specimen, teach
from pv29_metabolic_owner import MetabolicOwner


class CohortSession:
    def __init__(self, cache, now_ms):
        self.folder = TemporaryDirectory(
            prefix="f1-native-cohort-", dir=Path(str(cache)).resolve(strict=True)
        )
        self.root = Path(self.folder.name).resolve()
        self.manifest = contract()
        self.index = 0
        self.failed = False
        self.previous_finish = None
        try:
            examples = [
                (specimen(self.root / name, name), label)
                for name, label in (
                    ("valid", True),
                    ("pending", False),
                    ("wrong_receipt", False),
                    ("missing_log", False),
                    ("false_integrity", False),
                )
            ]
            if teach(examples) != self.manifest["rule"]:
                raise ValueError("curriculum provenance mismatch")
            self.owner = MetabolicOwner(self.root / "recovery.json", int(now_ms))
        except BaseException:
            self.folder.cleanup()
            raise

    def manifest_json(self):
        return json.dumps(self.manifest, sort_keys=True)

    def _capture(self, host):
        return capture_step(host, self.owner, self.index)

    def step_json(self, host, index):
        if self.failed or int(index) != self.index:
            raise ValueError("invalid cohort sequence")
        start = int(host.elapsedMillis())
        if int(host.getCalls()) != 0:
            raise ValueError("fresh transport required")
        outcome = self._capture(host)
        finish = int(host.elapsedMillis())
        if outcome["status"] == "MEASURED":
            if (
                self.previous_finish is not None
                and start - self.previous_finish < 15000
            ):
                self.failed = True
                raise ValueError("recovery floor violated")
            outcome["record"].update(index=self.index, start_ms=start, finish_ms=finish)
            self.previous_finish = finish
            self.index += 1
        elif (
            outcome["transport_calls"] != 0
            or outcome.get("reason") != "shared_recovery"
        ):
            self.failed = True
        return json.dumps(outcome, sort_keys=True)

    def close(self):
        try:
            self.owner.close()
        finally:
            self.folder.cleanup()
