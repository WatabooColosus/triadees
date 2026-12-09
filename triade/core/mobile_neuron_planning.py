"""Central-led local neuron planning, not activation or education execution."""

from pathlib import Path
from typing import Any

from triade.neurons.curriculum import operational_curriculum

from .bodega import Bodega
from .central import Central
from .contracts import InputPacket
from .crystal import Crystal
from .hypothalamus import Hypothalamus
from .neuron_formation_pipeline import form_candidate


def plan_mobile_neuron(
    db_path: Path, *, evidence_refs: list[str], reason: str
) -> dict[str, Any]:
    """Prepare a bounded candidate from a trusted local observation caller.

    Evidence references are not proof of verified evidence. No execution
    permit, registry write, curriculum execution, or promotion is granted.
    """
    if reason != "response_echo":
        return {"status": "unsupported_need", "execution_authorized": False}
    packet = InputPacket(
        "Verificar repetición de respuesta.",
        source="synthetic_lab",
    )
    # Match the existing mobile cognitive slice: no desktop hardware probes
    # or mood/pattern persistence during a proposal.
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="neuron-plan-") as directory:
        hypo = Hypothalamus(
            model_client=None, db_path=str(Path(directory) / "hypo.sqlite3")
        )
        signals = hypo._analyze_rules(packet, mood=None)
    memory = Bodega(db_path=db_path).recall(packet)
    crystal = Crystal().regulate(signals, memory)
    central = Central(model_client=None)
    decision = central.plan_learning_candidate(
        packet,
        signals,
        memory,
        crystal,
        need=reason,
        evidence_refs=evidence_refs,
        registry_path=db_path,
        capability_name="neurona-educadora-de-salida",
        capability_domain="output_governance",
        capability_trigger="response_echo",
    )
    result = {
        "status": "blocked",
        "central": decision,
        "hypothalamus_feedback": Hypothalamus.review_learning_proposal(
            signals, decision
        ),
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
    }
    if not decision["proposal_allowed"] or not decision["capability_reuse_checked"]:
        return result
    lookup = decision["capability_lookup"]["status"]
    if lookup == "existing_requires_review":
        return result
    if lookup == "no_match":
        result["candidate"] = form_candidate(
            {
                "name": "neurona-educadora-de-salida",
                "mission": "Estudiar repetición de salida y proponer pruebas verificables.",
                "domain": "output_governance",
                "source": "central_review",
                "triggers": ["response_echo"],
                "inputs_allowed": ["operational_metadata"],
                "outputs_allowed": ["diagnostic_proposal"],
            },
            candidate_only=True,
        )
    elif lookup != "compatible_definition":
        return result
    result["curriculum"] = operational_curriculum(reason)
    result["status"] = "candidate_plan"
    return result
