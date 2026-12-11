"""CI-only native refuerzo using the existing bounded cohort lifecycle."""

from f1_education_cohort_capture import capture_manifest_step
from f1_education_remediation import LESSON
from f1_native_cohort_session import CohortSession
from f1_remediation_pilot import manifest
from f1_remediation_source import SOURCE


class RemediationSession(CohortSession):
    def __init__(self, cache, now_ms):
        plan = manifest(SOURCE)
        if len(plan["steps"]) != 18:
            raise ValueError("unexpected pilot size")
        super().__init__(cache, now_ms)
        if self.manifest["rule"] != plan["rule"]:
            self.close()
            raise ValueError("remediation rule mismatch")
        self.manifest = plan

    def _capture(self, host):
        return capture_manifest_step(
            host, self.owner, self.index, self.manifest, lesson_text=LESSON
        )
