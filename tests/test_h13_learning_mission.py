"""Synthetic checks for candidate-only learning mission handoff."""

import pytest

from triade.qualia.contracts import NeuronExperience, QualiaState
from triade.qualia.learning_mission import propose_learning_mission


def test_candidate_route_and_reuse() -> None:
    state = QualiaState(run_id="r", curiosity=0.8)
    exp = NeuronExperience(
        run_id="r",
        proposed_learning="Learn a reusable capability",
        evidence_refs=["synthetic:1"],
    )
    result = propose_learning_mission(
        state=state, experience=exp, reuse_capability=True
    )
    assert result["status"] == "candidate_plan"
    assert "reuse_capability" in result["steps"]
    assert "creator" not in result["steps"]
    assert result["execution_authorized"] is False
    assert result["promotion_allowed"] is False
    assert result["evidence_verified"] is False


def test_curiosity_does_not_invent_need() -> None:
    result = propose_learning_mission(
        state=QualiaState(run_id="r", curiosity=1.0),
        experience=NeuronExperience(run_id="r"),
        reuse_capability=False,
    )
    assert result["status"] == "observe"


@pytest.mark.parametrize(
    ("risk", "saturation", "expected"),
    [(0.9, 0.9, "safety_review"), (0.0, 0.9, "defer_resource_review")],
)
def test_safety_and_resource_review(
    risk: float, saturation: float, expected: str
) -> None:
    result = propose_learning_mission(
        state=QualiaState(run_id="r", risk=risk, saturation=saturation),
        experience=NeuronExperience(run_id="r", proposed_learning="learn"),
        reuse_capability=False,
    )
    assert result["status"] == expected
    assert result["steps"] == []


def test_foreign_and_invalid_state() -> None:
    exp = NeuronExperience(run_id="r")
    for state in (
        QualiaState(run_id="foreign"),
        QualiaState(run_id="r", curiosity=float("nan")),
    ):
        with pytest.raises(ValueError):
            propose_learning_mission(
                state=state, experience=exp, reuse_capability=False
            )


def test_missing_evidence_is_not_learning() -> None:
    result = propose_learning_mission(
        state=QualiaState(run_id="r"),
        experience=NeuronExperience(run_id="r", proposed_learning="learn"),
        reuse_capability=False,
    )
    assert result["status"] == "needs_evidence"
    assert result["steps"] == []
