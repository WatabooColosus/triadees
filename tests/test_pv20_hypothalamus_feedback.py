"""Operational feedback cannot override primary signals or grant execution."""

import pytest

from triade.core.contracts import SignalPacket
from triade.core.hypothalamus import Hypothalamus

REFS = [str(i) * 64 for i in range(3)]


@pytest.mark.parametrize("risk", ["low", "medium", "high", "critical"])
def test_metadata_modulation_preserves_primary_signals(risk):
    original = SignalPacket("run", "learning", "neutral", "high", risk)
    before = original.to_dict()
    updated, receipt = Hypothalamus.preview_operational_need(
        original, occurrences=3, evidence_refs=REFS
    )
    assert original.to_dict() == before
    for key in ("risk", "urgency", "tone", "intent", "pv7", "run_id"):
        assert updated.to_dict()[key] == before[key]
    assert updated.notes != original.notes
    assert receipt["signal"]["confidence"] == 0
    assert receipt["state_written"] is False


def test_duplicate_evidence_rejected():
    original = SignalPacket("run", "learning", "neutral", "low", "low")
    with pytest.raises(ValueError, match="invalid operational evidence"):
        Hypothalamus.preview_operational_need(
            original, occurrences=3, evidence_refs=["a" * 64] * 3
        )


def test_feedback_respects_central_denial():
    original = SignalPacket("run", "learning", "neutral", "low", "critical")
    decision = {
        "route": {"run_id": "run"},
        "safety": {"run_id": "run", "status": "requires_human_approval"},
        "proposal_allowed": False,
        "capability_lookup": {"status": "compatible_definition"},
    }
    report = Hypothalamus.review_learning_proposal(original, decision)
    assert report["action"] == "defer"
    assert report["execution_authorized"] is False
    assert report["learning_admitted"] is False
    decision["route"]["run_id"] = "foreign"
    with pytest.raises(ValueError, match="cross-run"):
        Hypothalamus.review_learning_proposal(original, decision)
