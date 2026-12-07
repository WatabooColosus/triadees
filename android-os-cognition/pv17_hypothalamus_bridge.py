"""Shadow integration with the existing Hypothalamus; no production effects."""

from __future__ import annotations

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv16_qualia_candidate import observe

from triade.core.contracts import SignalPacket
from triade.core.hypothalamus import Hypothalamus


def preview(
    hypothalamus: Hypothalamus,
    signals: SignalPacket,
    rule: Rule,
    *,
    subject: str,
    evidence: tuple[Evidence, ...],
) -> dict:
    """Use canonical modulation while keeping epistemic and operational risk apart."""
    result = observe(rule, run_id=signals.run_id, subject=subject, evidence=evidence)
    bundle = result["qualia"]
    original = signals.to_dict()
    source = bundle["signal"]
    if source["run_id"] != signals.run_id:
        raise RuntimeError("cross-run Qualia signal")
    safe_signal = {
        **source,
        "risk": 0.0,
        "urgency": 0.0,
        "tone_hint": signals.tone,
        "intensity": 1.0,
    }
    proposed = hypothalamus.apply_qualia_signals(signals, [safe_signal])
    for field in ("run_id", "intent", "tone", "risk", "urgency", "pv7", "timestamp"):
        if getattr(proposed, field) != original[field]:
            raise RuntimeError("operational signal changed in shadow mode")
    if signals.to_dict() != original:
        raise RuntimeError("original signal mutated")
    status = result["ontology"]["status"]
    proposed.notes.append(
        f"PV17 hipótesis ontológica: {status}; verificar procedencia."
    )
    return {
        "original": original,
        "preview": proposed.to_dict(),
        "epistemic_status": status,
        "epistemic_hint": result["decision_hint"],
        "evidence_refs": list(bundle["central_packet"]["evidence_refs"]),
        "central_packet": bundle["central_packet"],
        "learning_admitted": False,
        "persisted": False,
        "production_activated": False,
        "scope": "shadow_only",
    }
