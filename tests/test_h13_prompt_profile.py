import pytest

from triade.hypothalamus.prompt_profile import propose_prompt_profile


def profile(**overrides):
    values = {
        "humility": 0.8,
        "patience": 0.8,
        "diligence": 0.8,
        "curiosity": 0.8,
        "uncertainty": 0.7,
        "load": 0.2,
        "risk": "low",
    }
    return propose_prompt_profile(**(values | overrides))


def test_candidate():
    result = profile()
    assert result["status"] == "candidate_profile"
    assert "identify_relevant_knowledge_gaps" in result["input_hints"]
    assert "check_requested_deliverables" in result["output_hints"]
    assert result["preserve_user_request"] is True
    assert result["preserve_system_policy"] is True
    assert result["execution_authorized"] is False
    assert result["promotion_allowed"] is False


@pytest.mark.parametrize(
    "risk,load,status",
    [("high", 0.9, "safety_review"), ("low", 0.8, "resource_review")],
)
def test_defer(risk, load, status):
    result = profile(risk=risk, load=load)
    assert result["status"] == status
    assert result["input_hints"] == result["output_hints"] == []


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -0.1, 1.1, True])
def test_invalid(bad):
    with pytest.raises(ValueError):
        profile(curiosity=bad)
