"""F1.6.4c: fixed educational recall experiment, never a production authority."""

import json

from f1_education_bodega_probe import SCOPE, recover
from f1_education_cohort_capture import capture_manifest_step
from f1_education_cohort_review import MODEL_SHA
from f1_education_recall_review import NATIVE_SHA
from f1_education_recall_review import manifest as manifest
from f1_education_recall_review import review_recall as review_recall
from mobile_governor import admission

from triade.constitution.autonomy import AutonomyClass, authorize_task
from triade.core.central import Central
from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.core.safety import Safety


def admitted(host):
    decision = authorize_task("neuron_education_cycle")
    if (
        not decision.allowed
        or decision.autonomy_class is not AutonomyClass.AUTO_EXPERIMENTAL
    ):
        return False
    try:
        if host.allowed() is not True or host.foregroundPending() is not False:
            return False
        reading = json.loads(str(host.readResources()))
        age = reading.get("ageMillis")
        return (
            type(age) is int
            and 0 <= age <= 5000
            and admission(reading)["status"] == "PASS"
            and reading["ramMiB"] >= 2048
            and reading["thermal"] == 0
            and (reading["batteryPercent"] >= 50 or reading["charging"] is True)
            and host.allowed() is True
            and host.foregroundPending() is False
        )
    except Exception:  # noqa: BLE001 - native host boundary fails closed
        return False


def step(db, anchor, source, native, host, owner, index, *, scope):
    blocked = {
        "status": "BLOCKED",
        "transport_calls": 0,
        "production": False,
        "promotion_allowed": False,
    }
    if scope != SCOPE or not admitted(host):
        return {**blocked, "reason": "scope_or_authority"}
    plan = manifest(source)
    if type(index) is not int or not 0 <= index < len(plan["steps"]):
        return {**blocked, "reason": "unknown_case"}
    case = plan["steps"][index]
    candidate = recover(
        db,
        anchor,
        source,
        native,
        scope=scope,
        model_sha=MODEL_SHA,
        permitted=admitted(host),
    )
    if candidate["status"] != "CANDIDATE_REVIEW":
        return {**blocked, "reason": "candidate_unavailable"}
    packet = InputPacket(
        "Revisar evidencia de mantenimiento en laboratorio formativo.",
        source="trusted_education_lab",
        context={"case_id": case["case_id"], "evidence_ref": NATIVE_SHA},
    )
    signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", "low")
    # Candidate content is deliberately excluded from ordinary semantic memory.
    memory = MemoryPacket(packet.run_id)
    crystal = Crystal().regulate(signals, memory)
    central_plan = Central(model_client=None).plan(packet, signals, memory, crystal)
    safety = Safety().review(signals, central_plan, crystal, memory)
    if (
        central_plan.run_id != packet.run_id
        or safety.run_id != packet.run_id
        or central_plan.tools
        or safety.status != "approved"
        or safety.human_approval_required
        or not admitted(host)
    ):
        return {**blocked, "reason": "central_safety"}
    assisted = case["phase"] == "assisted"
    start = int(host.elapsedMillis())
    outcome = capture_manifest_step(
        host,
        owner,
        index,
        plan,
        lesson_text=candidate["lesson"] if assisted else None,
    )
    if outcome["status"] != "MEASURED":
        return outcome
    if not admitted(host):
        return {**blocked, "status": "NOT_VERIFIED", "transport_calls": 1}
    outcome["record"].update(
        index=index,
        start_ms=start,
        finish_ms=int(host.elapsedMillis()),
        central_run_id=packet.run_id,
        safety=safety.status,
        storage_id=candidate["storage_id"] if assisted else None,
        source_sha256=NATIVE_SHA if assisted else None,
    )
    return outcome
