"""Capture a single predeclared education measurement; never schedule or promote."""

from f1_education_cohort_review import contract, digest
from f1_model_curriculum_probe import measure
from pv31_native_capture import Capture


class CohortCapture(Capture):
    def __init__(self, host):
        super().__init__(host)
        self.request = None

    def generate(self, system, prompt, limit):
        if self.request is not None or limit != 8:
            raise ValueError("one bounded cohort generation required")
        self.request = {
            "system_sha256": digest(system),
            "prompt_sha256": digest(prompt),
        }
        return super().generate(system, prompt, limit)


def capture_step(host, owner, index):
    return capture_manifest_step(host, owner, index, contract())


def capture_manifest_step(host, owner, index, manifest, *, lesson_text=None):
    if type(index) is not int or not 0 <= index < len(manifest["steps"]):
        raise ValueError("unknown cohort step")
    step = manifest["steps"][index]
    capture = CohortCapture(host)
    before = int(host.getCalls())
    report = measure(
        capture,
        owner,
        step["features"],
        step["phase"],
        manifest["rule"],
        lesson_text=lesson_text,
    )
    calls = int(host.getCalls()) - before
    base = {
        "status": "NOT_VERIFIED",
        "transport_calls": calls,
        "production": False,
        "promotion_allowed": False,
    }
    if (
        report["status"] != "MEASURED"
        or calls != 1
        or capture.call is None
        or capture.request is None
        or owner.snapshot(int(host.elapsedMillis()))["status"] != "REST"
        or host.allowed() is not True
        or host.foregroundPending() is not False
    ):
        return {**base, "reason": report.get("reason", report["status"])}
    return {
        **base,
        "status": "MEASURED",
        "record": {
            "case_id": step["case_id"],
            "phase": step["phase"],
            **capture.request,
            "recovery_status": "REST",
            "transport_calls": calls,
            "native_call": capture.call,
            "report": report,
        },
    }
