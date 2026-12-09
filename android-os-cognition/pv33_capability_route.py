"""PV33.3: explicit candidate-only Central capability routing, no model fallback."""

import json
import re

from mobile_cycle import is_response_echo
from mobile_governor import admission
from pv29_metabolic_coordination import review
from pv31_independent_review import digest
from pv32_candidate_memory import recover
from pv32_specialized_creator import CAPABILITY, MAX_INPUT_BYTES

TASK = "response_echo"


def _ready(host):
    if host.allowed() is not True or host.foregroundPending() is not False:
        return False
    reading = json.loads(str(host.readResources()))
    age = reading.get("ageMillis")
    if (
        type(age) is not int
        or not 0 <= age <= 5000
        or admission(reading)["status"] != "PASS"
    ):
        return False
    shared = review(
        str(host.restLedgerPath()),
        reading,
        permitted=host.allowed() is True,
        foreground_pending=host.foregroundPending(),
    )
    return (
        shared["status"] in {"UNAVAILABLE", "OBSERVE_ONLY"}
        and host.allowed() is True
        and host.foregroundPending() is False
    )


def route(directory, candidate_id, task, inputs, host):
    """An explicit diagnostic request; no free-text inference or activation."""
    base = {
        "scope": "pv33_candidate_capability_route",
        "director": "central",
        "model_calls": 0,
        "model_fallback": False,
        "execution_authorized": False,
        "production": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "stable_memory_written": False,
    }

    def reject(status, reason):
        return {**base, "status": status, "reason": reason, "observed": None}

    if task != TASK:
        return reject("NOT_APPLICABLE", "unsupported_task")
    if type(candidate_id) is not str or not re.fullmatch(r"[0-9a-f]{64}", candidate_id):
        return reject("BLOCKED", "candidate_identity")
    if type(inputs) is not dict or set(inputs) != {"question", "answer"}:
        return reject("BLOCKED", "input_schema")
    question, answer = inputs["question"], inputs["answer"]
    try:
        if not all(
            type(value) is str
            and value.strip()
            and 1 <= len(value.encode("utf-8")) <= MAX_INPUT_BYTES
            for value in (question, answer)
        ):
            return reject("BLOCKED", "input_budget")
        if not _ready(host):
            return reject("DEFERRED", "authority_or_resources")
        # Recover once. Bodega independently reconstructs the complete source
        # chain; the fixed detector does not need to reconstruct it per call.
        record, _, _ = recover(directory, candidate_id)
        procedure = record["procedure"]
        if (
            record["capability"] != CAPABILITY
            or record["status"] != "candidate_only"
            or record["review_disposition"] != "candidate_for_governed_review"
            or procedure["capability"] != CAPABILITY
            or procedure["execution_authorized"] is not False
        ):
            return reject("BLOCKED", "candidate_disposition")
        if not _ready(host):
            return reject("DEFERRED", "authority_or_resources")
        observed = is_response_echo(question, answer)
        if type(observed) is not bool or not _ready(host):
            return reject("DISCARDED", "output_or_authority")
        result = {
            **base,
            "status": "OBSERVED",
            "route": "symbolic_candidate",
            "candidate_id": candidate_id,
            "procedure_sha256": procedure["procedure_sha256"],
            "input_sha256": digest([question, answer]),
            "observed": observed,
        }
        return {**result, "receipt_sha256": digest(result)}
    except Exception:  # noqa: BLE001 - host and candidate storage fail closed
        return reject("BLOCKED", "host_or_evidence")
