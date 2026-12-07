"""Regression checks for independent PV-14 temporal relaxation."""

import pytest

from triade.hypothalamus.vice_virtue import ALL_DIMENSIONS, ViceVirtueState


@pytest.mark.parametrize("initial", [0.0, 0.2, 0.5, 0.8, 1.0])
def test_long_rest_stops_at_neutral(initial: float) -> None:
    state = ViceVirtueState.from_dict(dict.fromkeys(ALL_DIMENSIONS, initial))
    state.decay(seconds=86400, rate=0.005)
    assert state.to_dict() == dict.fromkeys(ALL_DIMENSIONS, 0.5)
    state.decay(seconds=86400, rate=0.005)
    assert state.to_dict() == dict.fromkeys(ALL_DIMENSIONS, 0.5)


def test_independent_virtue_and_sin_rates() -> None:
    state = ViceVirtueState.from_dict({"humildad": 0.8, "orgullo": 0.9})
    state.set_decay_rate("humildad", 0.05)
    state.set_decay_rate("orgullo", 0.02)
    state.decay(seconds=60)
    assert state.virtue("humildad") == pytest.approx(0.75)
    assert state.sin("orgullo") == pytest.approx(0.88)
    assert state.sin("orgullo") != pytest.approx(1 - state.virtue("humildad"))


@pytest.mark.parametrize("seconds", [-1.0, float("inf"), float("nan")])
def test_invalid_time_leaves_state_unchanged(seconds: float) -> None:
    state = ViceVirtueState.from_dict({"humildad": 0.8})
    before = state.to_dict()
    with pytest.raises(ValueError):
        state.decay(seconds=seconds)
    assert state.to_dict() == before


@pytest.mark.parametrize("rate", [-0.1, float("inf"), float("nan")])
def test_invalid_rate_leaves_state_unchanged(rate: float) -> None:
    state = ViceVirtueState.from_dict({"humildad": 0.8})
    before = state.to_dict()
    with pytest.raises(ValueError):
        state.decay(rate=rate)
    with pytest.raises(ValueError):
        state.set_decay_rate("humildad", rate)
    assert state.to_dict() == before


def test_invalid_last_dimension_cannot_partially_mutate() -> None:
    state = ViceVirtueState.from_dict({"humildad": 0.8, "pereza": 0.9})
    state._decay_rates["pereza"] = float("nan")
    before = state.to_dict()
    with pytest.raises(ValueError):
        state.decay(seconds=60)
    assert state.to_dict() == before


def test_zero_elapsed_preserves_state() -> None:
    state = ViceVirtueState.from_dict({"humildad": 0.8, "orgullo": 0.8})
    before = state.to_dict()
    state.decay(seconds=0)
    assert state.to_dict() == before
