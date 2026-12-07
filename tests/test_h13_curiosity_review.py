"""Candidate needs cannot grant authority or confirm knowledge."""

import pytest

from triade.qualia.curiosity_review import review_needs


def _reports():
    ontology = {
        "run_id": "r",
        "packet_id": "p",
        "verified": False,
        "promotion_allowed": False,
        "has_conflict": True,
        "nodes": [{"source_ref": None}],
        "relations": [{"provenance": "missing_or_invalid"}],
    }
    history = {
        "run_id": "r",
        "experience_id": "e",
        "verified": False,
        "promotion_allowed": False,
        "comparisons": [
            {"comparison": "changed_recorded_content"},
            {"comparison": "same_recorded_content", "new_declared_refs": 0},
        ],
    }
    return ontology, history


def test_four_distinct_review_needs():
    ontology, history = _reports()
    result = review_needs(
        run_id="r", packet_id="p", experience_id="e", ontology=ontology, history=history
    )
    assert result["needs"] == [
        "review_declared_ontological_conflict",
        "investigate_missing_provenance",
        "investigate_historical_change",
        "seek_independent_corroboration",
    ]
    assert result["verified"] is False
    assert result["execution_authorized"] is False
    assert result["promotion_allowed"] is False


def test_no_identified_gap_is_observation():
    ontology, history = _reports()
    ontology["has_conflict"] = False
    ontology["nodes"] = [{"source_ref": "declared:source"}]
    ontology["relations"] = []
    history["comparisons"] = [
        {"comparison": "same_recorded_content", "new_declared_refs": 1}
    ]
    result = review_needs(
        run_id="r", packet_id="p", experience_id="e", ontology=ontology, history=history
    )
    assert result["status"] == "observe"
    assert result["needs"] == []


@pytest.mark.parametrize("key,value", [("run_id", "foreign"), ("verified", True)])
def test_reject_foreign_or_promoted_report(key, value):
    ontology, history = _reports()
    history[key] = value
    with pytest.raises(ValueError):
        review_needs(
            run_id="r",
            packet_id="p",
            experience_id="e",
            ontology=ontology,
            history=history,
        )
