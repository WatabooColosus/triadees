"""Archive bounded synthetic inference evidence without granting authority."""

import json
import re
from hashlib import sha256
from pathlib import Path

from echo_evaluation import HELD_OUT

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.crystal import Crystal
from triade.core.mobile_neuron_planning import plan_mobile_neuron
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience

PHASES = ("baseline", "assisted", "unassisted_repeat")
MISSION = "Evaluar asistencia contextual en detección de eco."


def archive_echo_observation(db_path: Path, report: dict, *, parent_id=""):
    """Lab-only: no inference, no worker permit, no stable memory or learning."""
    phase = report.get("phase")
    case_id = report.get("case_id")
    case = next((row for row in HELD_OUT if row[0] == case_id), None)
    observed = report.get("observed")
    digest = report.get("answer_sha256")
    if (
        case is None
        or phase not in PHASES
        or (observed is not None and type(observed) is not bool)
        or report.get("expected") is not case[3]
        or report.get("passed") is not (observed is case[3])
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or any(
            report.get(flag) is not False
            for flag in (
                "native_execution_attested",
                "weights_updated",
                "learning_demonstrated",
                "promotion_allowed",
            )
        )
    ):
        raise ValueError("invalid synthetic education report")
    bus = QualiaBus(db_path=db_path, allow_learning=False, archive_packets=True)
    parent = bus.continuity.restore_packet(parent_id) if parent_id else None
    if phase == "baseline":
        if parent is not None:
            raise ValueError("baseline cannot have a parent")
    else:
        if parent is None or parent.experience.get("source_type") != "echo_lab":
            raise ValueError("previous education observation required")
        previous = json.loads(parent.experience["observation"])
        if (
            previous.get("case_id") != case_id
            or previous.get("phase") != PHASES[PHASES.index(phase) - 1]
        ):
            raise ValueError("education observation sequence mismatch")
    observation = json.dumps(
        {
            "case_id": case_id,
            "phase": phase,
            "expected": case[3],
            "observed": observed,
            "passed": report["passed"],
            "answer_sha256": digest,
            "scope": "synthetic_lab_unverified",
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    evidence = "sha256:" + sha256(observation.encode("utf-8")).hexdigest()
    run = InputPacket("Evaluación educativa sintética", source="synthetic_lab")
    Bodega(db_path=db_path).create_run(run)
    packet = bus.publish_qualia_packet(
        NeuronExperience(
            run_id=run.run_id,
            neuron_type="educator",
            source="echo_inference_lab",
            source_type="echo_lab",
            mission=MISSION,
            observation=observation,
            confidence=0.0,
            evidence_refs=[evidence],
        ),
        parent_packet_id=parent.id if parent else "",
        parent_run_id=parent.run_id if parent else "",
        ingest_learning=False,
    )
    result = {
        "packet_id": packet.id,
        "evidence_ref": evidence,
        "scope": "synthetic_lab_unverified",
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
    }
    if phase == "unassisted_repeat":
        window = bus.continuity.restore_window(packet.id, predecessors=2)
        result["crystal"] = Crystal().compare_experience_chain(
            window[0], window[1:], bus.continuity
        )
        if not report["passed"]:
            result["central_review"] = plan_mobile_neuron(
                db_path, evidence_refs=[evidence], reason="response_echo"
            )
    return result
