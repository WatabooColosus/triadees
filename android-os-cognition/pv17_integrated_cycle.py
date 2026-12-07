"""Offline end-to-end shadow acceptance, not a resident Android runtime."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from pv16_language_candidate import Evidence
from pv16_learning_ledger import record, recover
from pv16_ontology_candidate import Rule
from pv17_central_bridge import plan_shadow
from pv17_crystal_continuity import experiment
from pv17_neuron_formation import propose
from pv17_rest_policy import RestState, advise
from teaching_receipt_candidate import digest

from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.metabolism.contracts import MetabolicNeed
from triade.metabolism.policy import PolicyEngine


def run_shadow(
    packet: InputPacket,
    signals: SignalPacket,
    memory: MemoryPacket,
    rule: Rule,
    *,
    subject: str,
    evidence: tuple[Evidence, ...],
    samples: tuple[tuple[dict, int], ...],
    policy: PolicyEngine,
    receipt: dict,
    expected_anchor: str,
) -> dict:
    if not packet.run_id or {signals.run_id, memory.run_id} != {packet.run_id}:
        raise ValueError("cross-run inputs")
    if not 1 <= len(samples) <= 32:
        raise ValueError("sample budget exceeded")
    state = RestState()
    need = MetabolicNeed("pv17-shadow", "learning_evaluation")
    for reading, now_ns in samples:
        state, rest = advise(
            reading,
            now_ns=now_ns,
            previous=state,
            need=need,
            policy=policy,
            mode="full",
        )
    result = {
        "run_id": packet.run_id,
        "rest": rest,
        "production_activated": False,
        "execution_authorized": False,
        "learning_admitted": False,
        "native_calls": 0,
        "physical_android": False,
        "capture_authenticated": False,
    }
    if rest["recommendation"] != "eligible_for_native_review":
        return {**result, "status": "deferred"}
    crystal = Crystal().regulate(signals, memory)
    central = plan_shadow(
        packet, signals, memory, crystal, rule, subject=subject, evidence=evidence
    )
    result["central"] = central
    if central["safety"]["status"] != "approved":
        return {**result, "status": "safety_deferred"}
    with TemporaryDirectory(prefix="pv17-cycle-") as root:
        db = Path(root) / "comparison.db"
        anchor = record(
            db,
            profile="shadow",
            candidate=packet.run_id,
            receipt=receipt,
            expected_anchor=expected_anchor,
        )
        assessment = recover(
            db,
            profile="shadow",
            candidate=packet.run_id,
            expected_envelope_anchor=anchor,
        )
        formation = propose(receipt, expected_anchor=expected_anchor)
        continuity = experiment(
            signals, memory, rule, subject=subject, evidence=evidence
        )
        if (
            central["epistemic_status"] != continuity["status"]
            or assessment["learning_admitted"]
            or formation["activated"]
            or continuity["stable_memory_written"]
        ):
            raise RuntimeError("shadow cycle contract mismatch")
        result.update(
            {
                "status": "shadow_complete",
                "assessment": assessment,
                "formation": formation,
                "continuity": continuity,
                "ledger_anchor": anchor,
            }
        )
    return {**result, "trace_sha256": digest(result)}
