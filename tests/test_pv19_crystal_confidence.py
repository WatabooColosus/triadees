"""Crystal must not upgrade an unverified Qualia observation's confidence."""

from types import SimpleNamespace

import pytest

from triade.core.crystal import Crystal
from triade.qualia.contracts import QualiaSignal


def packet(signal):
    return SimpleNamespace(
        run_id="pv19-confidence",
        signal=signal,
        state=None,
        meaning=None,
        continuity=None,
        fragmentation=None,
    )


@pytest.mark.parametrize("confidence", [0.0, None])
def test_unverified_confidence_remains_zero(confidence):
    signal = QualiaSignal(run_id="pv19-confidence", confidence=confidence)
    result = Crystal().regulate_from_packet(packet(signal))
    assert result.ethics_vector["phi_memory"] == 0.62
    assert result.depth <= 0.55
    assert "Memoria con baja confianza: respuesta prudente." in result.regulation_notes


@pytest.mark.parametrize("confidence", [0.25, 0.5, 1.0])
def test_valid_confidence_preserves_original_formula(confidence):
    signal = QualiaSignal(run_id="pv19-confidence", confidence=confidence)
    result = Crystal().regulate_from_packet(packet(signal))
    assert result.ethics_vector["phi_memory"] == round(0.62 + confidence * 0.38, 3)


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), float("inf")])
def test_invalid_confidence_rejected(confidence):
    signal = QualiaSignal(run_id="pv19-confidence", confidence=confidence)
    with pytest.raises(ValueError, match="confidence"):
        Crystal().regulate_from_packet(packet(signal))


def test_missing_signal_rejected_without_inventing_confidence():
    with pytest.raises(ValueError, match="signal required"):
        Crystal().regulate_from_packet(packet(None))
