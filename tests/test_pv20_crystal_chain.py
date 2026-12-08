"""Real Qualia packets and anchored ancestry; no stable identity updates."""

import pytest

from triade.core.crystal import Crystal
from triade.qualia.bus import QualiaBus
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience


def publish(bus, run, observation, parent=None, mission="diagnóstico"):
    return bus.publish_qualia_packet(
        NeuronExperience(
            run_id=run,
            mission=mission,
            source_type="runtime",
            observation=observation,
            confidence=0.0,
        ),
        parent_packet_id=parent.id if parent else "",
        parent_run_id=parent.run_id if parent else "",
        ingest_learning=False,
    )


def test_comparison_uses_actual_ancestry_and_preserves_formula(tmp_path):
    db = tmp_path / "qualia.db"
    bus = QualiaBus(db_path=db)
    first = publish(bus, "r1", "La prueba pasó.")
    second = publish(bus, "r2", "El resultado fue favorable.", first)
    third = publish(bus, "r3", "La prueba no pasó.", second)
    engine = ContinuityEngine(db)
    crystal = Crystal()
    result = crystal.compare_experience_chain(third, [second, first], engine)
    current = crystal.regulate_from_packet(third)
    assert result["crystal"]["q_crystal"] == current.q_crystal
    assert result["crystal"]["ethics_vector"]["phi_memory"] == 0.62
    assert result["crystal"]["history_window"] == 2
    assert result["crystal"]["previous_q_crystal"] == (
        crystal.regulate_from_packet(second).q_crystal
    )
    assert result["status"] == "needs_review"
    assert result["contradiction_indications"] > 0
    assert result["identity_updated"] is False
    assert result["learning_admitted"] is False
    assert result["full_packet_authenticated"] is False
    assert engine.chain_length(third.continuity.chain_id) == 3


def test_reject_sibling_duplicate_foreign_context_and_tampered_observation(tmp_path):
    db = tmp_path / "qualia.db"
    bus = QualiaBus(db_path=db)
    first = publish(bus, "r1", "primera")
    second = publish(bus, "r2", "segunda", first)
    sibling = publish(bus, "r3", "hermana", first)
    third = publish(bus, "r4", "tercera", second)
    foreign = publish(bus, "r5", "otra", third, mission="otro dominio")
    engine = ContinuityEngine(db)
    crystal = Crystal()
    with pytest.raises(ValueError, match="ancestry mismatch"):
        crystal.compare_experience_chain(third, [sibling], engine)
    with pytest.raises(ValueError, match="duplicate"):
        crystal.compare_experience_chain(third, [second, second], engine)
    with pytest.raises(ValueError, match="context mismatch"):
        crystal.compare_experience_chain(foreign, [third], engine)
    first.experience["observation"] = "modificada"
    with pytest.raises(ValueError, match="provenance"):
        crystal.compare_experience_chain(second, [first], engine)
