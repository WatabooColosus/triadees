"""Fixed education probe under the shared experimental Android authority."""

import json

from echo_evaluation import HELD_OUT
from echo_metabolic_lab import EchoMetabolicLab
from pv29_metabolic_owner import open_owner
from triade.models.android_native_provider import AndroidNativeProvider


PHASES = ("baseline", "assisted", "unassisted_repeat")


def probe(host, case_id="echo-1", phase="baseline"):
    if case_id not in {row[0] for row in HELD_OUT} or phase not in PHASES:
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

    try:
        if not permitted() or foreground():
            return denied("authority")
        if host.modelPresent() is not True:
            return denied("model_missing")
        before = int(host.getCalls())
        lab = EchoMetabolicLab(
            AndroidNativeProvider(
                lambda system, prompt, limit: str(host.generate(system, prompt, limit))
            ),
            permitted=lambda: permitted() and host.modelPresent() is True,
            foreground_pending=foreground,
            read_resources=resources,
        )
        reason = lab._check()
        if reason is not None:
            return denied(reason)
        owner = open_owner(str(host.restLedgerPath()), int(host.elapsedMillis()))
        if not owner.reserve(
            int(host.elapsedMillis()),
            resources(),
            permitted=permitted(),
            foreground_pending=foreground(),
        ):
            return denied("shared_metabolic_recovery")
        successful = False
        try:
            result = lab.step(case_id, phase=phase)
            calls = int(host.getCalls()) - before
            successful = (
                result["status"] in {"MEASURED", "FAILED"}
                and calls == 1
                and result.get("report", {}).get("generation_ok") is True
                and lab._check() is None
            )
        finally:
            owner.finish(int(host.elapsedMillis()), successful=successful)
        return json.dumps(
            {
                **base,
                "status": "MEASURED" if successful else "NOT_VERIFIED",
                "transport_calls": calls,
                "report": result["report"] if successful else None,
                "recovery": owner.snapshot(int(host.elapsedMillis())),
            }
        )
    except Exception:  # noqa: BLE001 - foreign authority and ledger fail closed
        return json.dumps(
            {**base, "status": "NOT_VERIFIED", "reason": "host_or_ledger"}
        )
