"""Use the actual packet contract rather than a synthetic signal adapter."""

import pytest

from triade.core.crystal import Crystal
from triade.qualia.contracts import NeuronExperience, QualiaState
from triade.qualia.meaning import MeaningEngine
from triade.qualia.qualia_packet import MeaningScore, build_qualia_packet
from triade.qualia.router import QualiaRouter


def test_actual_qualia_packet_regulates_without_inflating_confidence():
    exp = NeuronExperience(run_id="r", observation="observación", confidence=0.0)
    signal = QualiaRouter().to_signal(exp)
    meaning = MeaningScore(**MeaningEngine().score(experience=exp))
    packet = build_qualia_packet(
        run_id="r",
        experience=exp.to_dict(),
        meaning=meaning,
        metadata={
            "signal": signal.to_dict(),
            "state": QualiaState(run_id="r").to_dict(),
        },
    )
    result = Crystal().regulate_from_packet(packet)
    assert result.ethics_vector["phi_memory"] == 0.62
    assert packet.to_dict()["meaning"]["identity_alignment"] == 0.4
    assert result.depth <= 0.55
    packet.metadata["signal"]["experience_id"] = "foreign"
    with pytest.raises(ValueError, match="provenance mismatch"):
        Crystal().regulate_from_packet(packet)
    packet.metadata["signal"] = signal.to_dict()
    packet.metadata["state"]["run_id"] = "foreign"
    with pytest.raises(ValueError, match="provenance mismatch"):
        Crystal().regulate_from_packet(packet)
    packet.metadata.pop("signal")
    with pytest.raises(ValueError, match="signal required"):
        Crystal().regulate_from_packet(packet)
