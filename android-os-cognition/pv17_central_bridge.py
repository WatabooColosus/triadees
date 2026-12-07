"""Use the original Central and Safety; this preview never executes a plan."""

from __future__ import annotations

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv17_hypothalamus_bridge import preview

from triade.core.central import Central, PlanStep
from triade.core.contracts import CrystalPacket, InputPacket, MemoryPacket, SignalPacket
from triade.core.hypothalamus import Hypothalamus
from triade.core.safety import Safety

_TASKS = {
    "known": "Verificar la procedencia de la hipótesis ontológica.",
    "unknown": "Verificar si existe evidencia pertinente adicional.",
    "contradictory": "Verificar y resolver el conflicto entre evidencias.",
    "unparsed": "Verificar la interpretación antes de utilizarla.",
}


def plan_shadow(
    input_packet: InputPacket,
    signals: SignalPacket,
    memory: MemoryPacket,
    crystal: CrystalPacket,
    rule: Rule,
    *,
    subject: str,
    evidence: tuple[Evidence, ...],
) -> dict:
    run_id = input_packet.run_id
    if not run_id or {signals.run_id, memory.run_id, crystal.run_id} != {run_id}:
        raise ValueError("cross-run inputs")
    modulation = preview(
        Hypothalamus.__new__(Hypothalamus),
        signals,
        rule,
        subject=subject,
        evidence=evidence,
    )
    proposed = SignalPacket(**modulation["preview"])
    plan = Central(model_client=None).plan(input_packet, proposed, memory, crystal)
    status = modulation["epistemic_status"]
    # Append a pending verification requirement, without granting a tool or
    # executing any step. No untrusted assertion becomes a plan instruction.
    step = PlanStep(
        id="pv17-ontology-verification",
        description=_TASKS[status],
        step_type="verification",
        assigned_to="central",
        dependencies=[plan.structured_steps[-1].id] if plan.structured_steps else [],
    )
    plan.structured_steps.append(step)
    plan.steps.append(step.description)
    safety = Safety().review(proposed, plan, crystal, memory)
    return {
        "run_id": run_id,
        "epistemic_status": status,
        "evidence_refs": modulation["evidence_refs"],
        "plan": plan.to_dict(),
        "safety": safety.to_dict(),
        "verification_required": True,
        "verification_completed": False,
        "execution_authorized": False,
        "learning_admitted": False,
        "production_activated": False,
    }
