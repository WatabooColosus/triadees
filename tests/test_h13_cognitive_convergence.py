"""Convergence of real candidate components on isolated synthetic SQLite."""

from dataclasses import replace
from pathlib import Path

import pytest

from triade.core.architecture_contract import review_experience
from triade.hypothalamus.prompt_profile import propose_prompt_profile
from triade.os.knowledge_graph import KnowledgeGraph
from triade.qualia.adapters import qualia_context_for_memory
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience, QualiaState
from triade.qualia.curiosity_review import review_needs
from triade.qualia.historical_contrast import contrast_history
from triade.qualia.learning_mission import propose_learning_mission
from triade.qualia.ontology_context import project_ontology


def test_candidate_convergence_across_runs(tmp_path: Path) -> None:
    db = tmp_path / "convergence.db"
    old = NeuronExperience(
        run_id="r1",
        neuron_id="synthetic-neuron",
        mission="synthetic capability review",
        source="synthetic-test",
        observation="initial observation",
        confidence=0.9,
        evidence_refs=["declared:initial"],
        created_at="2026-12-01T00:00:00+00:00",
    )
    first = QualiaBus(db).publish_qualia_packet(old, ingest_learning=False)
    current = replace(
        old,
        id="synthetic-current",
        run_id="r2",
        observation="changed observation",
        evidence_refs=["declared:current"],
        created_at="2026-12-02T00:00:00+00:00",
    )
    bus = QualiaBus(db)
    packet = bus.publish_qualia_packet(
        current,
        parent_packet_id=first.id,
        parent_run_id=old.run_id,
        ingest_learning=False,
    )
    assert packet.continuity.depth == 2
    assert packet.continuity.bridged_sessions == 1
    assert bus.continuity.chain_length(packet.continuity.chain_id) == 2
    recalled = qualia_context_for_memory(db, run_id=current.run_id)
    assert recalled["central_knowledge_packets"][0]["status"] == "hypothesis"

    graph = KnowledgeGraph(db)
    a = graph.add_fact("A", domain="synthetic", source_ref="declared:a")
    b = graph.add_claim("B", domain="synthetic")
    graph.add_relation(a, b, "contradicts")
    ontology = project_ontology(db, packet=packet, domain="synthetic", node_ids=[a, b])
    history = contrast_history(
        db,
        current_run_id=current.run_id,
        current_experience_id=current.id,
        history=[(old.run_id, old.id)],
    )
    review = review_needs(
        run_id=current.run_id,
        packet_id=packet.id,
        experience_id=current.id,
        ontology=ontology,
        history=history,
    )
    assert review["needs"] == [
        "review_declared_ontological_conflict",
        "investigate_missing_provenance",
        "investigate_historical_change",
    ]
    # Explicit test composition: Central has not authorized this request.
    state = QualiaState(**packet.metadata["state"])
    candidate = replace(current, proposed_learning=review["needs"][0])
    plan = propose_learning_mission(
        state=state, experience=candidate, reuse_capability=True
    )
    assert plan["status"] == "candidate_plan"
    assert "reuse_capability" in plan["steps"]
    assert "educator" in plan["steps"]
    assert plan["execution_authorized"] is False
    assert plan["promotion_allowed"] is False
    assert (
        review_experience(
            evidence=current.evidence_refs,
            verified=False,
            contradictions=review["needs"],
        )
        == "blocked"
    )

    profile = propose_prompt_profile(
        humility=0.8,
        patience=0.8,
        diligence=0.8,
        curiosity=state.curiosity,
        uncertainty=0.7,
        load=0.2,
        risk="low",
    )
    assert profile["preserve_user_request"] is True
    assert profile["promotion_allowed"] is False
    assert profile["execution_authorized"] is False

    with pytest.raises(ValueError):
        review_needs(
            run_id="foreign",
            packet_id=packet.id,
            experience_id=current.id,
            ontology=ontology,
            history=history,
        )
    assert bus.store.counts(current.run_id)["qualia_experiences"] == 1
