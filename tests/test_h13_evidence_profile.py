"""Candidate evidence modulation: no model calls or permission grants."""

import pytest

from triade.hypothalamus.evidence_profile import propose_evidence_profile
from triade.qualia.contracts import QualiaState
from triade.qualia.qualia_packet import EvidenceVector, QualiaPacket


def inputs():
    packet = QualiaPacket(
        run_id="r1",
        experience={"id": "e1", "run_id": "r1"},
        evidence=EvidenceVector(sources=["declared:e1"]),
        metadata={
            "state": QualiaState(
                run_id="r1", confidence=0.99, curiosity=0.8
            ).to_dict()
        },
    )
    return {
        "packet": packet,
        "ontology": {
            "run_id": "r1",
            "packet_id": packet.id,
            "nodes": [{"source_ref": "declared:source"}],
            "relations": [],
            "has_conflict": False,
            "verified": False,
            "promotion_allowed": False,
        },
        "history": {
            "run_id": "r1",
            "experience_id": "e1",
            "comparisons": [
                {"comparison": "same_recorded_content", "new_declared_refs": 0}
            ],
            "verified": False,
            "promotion_allowed": False,
        },
        "humility": 0.2,
        "patience": 0.2,
        "diligence": 0.2,
        "load": 0.2,
        "risk": "low",
    }


def test_high_confidence_is_not_verification():
    result = propose_evidence_profile(**inputs())
    assert result["evidence_status"] == "declared_not_verified"
    assert "state_material_uncertainty" in result["output_hints"]
    assert "seek_independent_corroboration" in result["input_hints"]
    assert result["verified"] is False
    assert result["execution_authorized"] is False
    assert result["promotion_allowed"] is False


def test_conflict_and_missing_provenance():
    args = inputs()
    args["ontology"]["has_conflict"] = True
    args["packet"].evidence.sources.clear()
    result = propose_evidence_profile(**args)
    assert result["uncertainty_floor"] == 1.0
    assert result["conflict_reported"] and result["missing_provenance"]
    assert "contrast_declared_conflicts" in result["input_hints"]
    assert "distinguish_missing_evidence_from_falsehood" in result["output_hints"]


def test_drift_and_history_change():
    args = inputs()
    args["packet"].fragmentation.drift_detected = True
    args["history"]["comparisons"][0]["comparison"] = "changed_recorded_content"
    result = propose_evidence_profile(**args)
    assert "review_experiential_continuity" in result["input_hints"]
    assert "contrast_historical_change" in result["input_hints"]


@pytest.mark.parametrize(
    "state_overrides,status",
    [
        ({"risk": 0.75, "saturation": 0.9}, "safety_review"),
        ({"saturation": 0.8}, "resource_review"),
    ],
)
def test_safety_and_resource_precedence(state_overrides, status):
    args = inputs()
    args["packet"].metadata["state"].update(state_overrides)
    args["ontology"]["has_conflict"] = True
    result = propose_evidence_profile(**args)
    assert result["status"] == status
    assert result["input_hints"] == result["output_hints"] == []


@pytest.mark.parametrize("key,value", [("confidence", True), ("risk", float("nan"))])
def test_invalid_state_rejected(key, value):
    args = inputs()
    args["packet"].metadata["state"][key] = value
    with pytest.raises(ValueError):
        propose_evidence_profile(**args)


@pytest.mark.parametrize("target", ["state", "ontology", "history"])
def test_foreign_report_rejected(target):
    args = inputs()
    report = args["packet"].metadata["state"] if target == "state" else args[target]
    report["run_id"] = "foreign"
    with pytest.raises(ValueError):
        propose_evidence_profile(**args)
