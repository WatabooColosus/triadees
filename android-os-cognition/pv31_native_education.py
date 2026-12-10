"""Fixed education probe under the shared experimental Android authority."""

import json

from echo_evaluation import HELD_OUT
from echo_metabolic_lab import EchoMetabolicLab
from pv29_metabolic_owner import open_owner
from triade.models.android_native_provider import AndroidNativeProvider

PHASES = ("baseline", "assisted", "unassisted_repeat")


def probe(host, case_id="echo-1", phase="baseline"):
    if case_id.startswith("transfer-"):
        from pv31_transfer_evaluation import CASES

        valid = phase == "unassisted_repeat" and case_id in {row[0] for row in CASES}
    else:
        valid = case_id in {row[0] for row in HELD_OUT} and phase in PHASES
    if not valid:
        raise ValueError("unsupported educational measurement")
    base = {
        "scope": "pv31_native_education_probe",
        "production": False,
        "native_execution_attested": False,
        "learning_admitted": False,
        "promotion_allowed": False,
    }

    def denied(reason):
        return json.dumps({**base, "status": "DEFERRED", "reason": reason})

    def permitted():
        return host.allowed() is True

    def foreground():
        return host.foregroundPending() is not False

    def resources():
        return json.loads(str(host.readResources()))

    stage = "authority"
    before = None
    try:
        if not permitted() or foreground():
            return denied("authority")
        if host.modelPresent() is not True:
            return denied("model_missing")
        stage = "transport_counter"
        before = int(host.getCalls())
        stage = "resource_admission"
        lab = EchoMetabolicLab(
            AndroidNativeProvider(
                lambda system, prompt, limit: str(host.generate(system, prompt, limit))
            ),
            permitted=lambda: permitted() and host.modelPresent() is True,
            foreground_pending=foreground,
            read_resources=resources,
            minimum_ram_mib=2048,
        )
        reason = lab._check()
        if reason is not None:
            return denied(reason)
        stage = "ledger_path"
        path = str(host.restLedgerPath())
        stage = "ledger_open"
        owner = open_owner(path, int(host.elapsedMillis()))
        stage = "ledger_reserve"
        if not owner.reserve(
            int(host.elapsedMillis()),
            resources(),
            permitted=permitted(),
            foreground_pending=foreground(),
        ):
            return denied("shared_metabolic_recovery")
        successful = False
        try:
            stage = "inference"
            result = lab.step(case_id, phase=phase)
            calls = int(host.getCalls()) - before
            successful = (
                result["status"] in {"MEASURED", "FAILED"}
                and calls == 1
                and result.get("report", {}).get("generation_ok") is True
                and lab._check() is None
            )
        finally:
            prior_stage = stage
            stage = "ledger_finish"
            owner.finish(int(host.elapsedMillis()), successful=successful)
            stage = prior_stage
        stage = "receipt"
        return json.dumps(
            {
                **base,
                "status": "MEASURED" if successful else "NOT_VERIFIED",
                "transport_calls": calls,
                "report": result["report"] if successful else None,
                "recovery": owner.snapshot(int(host.elapsedMillis())),
            }
        )
    except Exception as exc:  # noqa: BLE001 - foreign boundary fails closed
        calls = None
        if before is not None:
            try:
                calls = int(host.getCalls()) - before
            except Exception:  # noqa: BLE001 - telemetry may also be unavailable
                calls = None
        return json.dumps(
            {
                **base,
                "status": "NOT_VERIFIED",
                "reason": "host_or_ledger",
                "failure_stage": stage,
                "error_type": type(exc).__name__,
                "transport_calls": calls,
            }
        )
