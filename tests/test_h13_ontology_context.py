"""Synthetic SQLite checks for the isolated ontology projection."""

from pathlib import Path

import pytest

from triade.os.knowledge_graph import KnowledgeGraph
from triade.qualia.ontology_context import project_ontology
from triade.qualia.qualia_packet import build_qualia_packet


def test_projection_preserves_graph_and_packet(tmp_path: Path) -> None:
    db = tmp_path / "graph.db"
    graph = KnowledgeGraph(db)
    a = graph.add_fact("A", domain="test", source_ref="synthetic:a")
    b = graph.add_concept("B", domain="test")
    graph.add_relation(a, b, "supports", evidence_refs=["synthetic:edge"])
    packet = build_qualia_packet(run_id="r")
    before = packet.to_dict()
    first = project_ontology(db, packet=packet, domain="test", node_ids=[b, a])
    second = project_ontology(db, packet=packet, domain="test", node_ids=[a, b])
    assert first == second
    assert first["status"] == "candidate_context"
    assert first["relations"][0]["provenance"] == "declared_not_verified"
    assert first["verified"] is False
    assert first["promotion_allowed"] is False
    assert packet.to_dict() == before
    assert graph.count_nodes() == 2


def test_foreign_and_missing_nodes_rejected(tmp_path: Path) -> None:
    db = tmp_path / "graph.db"
    graph = KnowledgeGraph(db)
    a = graph.add_fact("A", domain="allowed")
    b = graph.add_fact("private", domain="other")
    packet = build_qualia_packet(run_id="r")
    for ids in ([a, b], [999], [], [True]):
        with pytest.raises(ValueError):
            project_ontology(db, packet=packet, domain="allowed", node_ids=ids)


def test_contradictions_without_foreign_disclosure(tmp_path: Path) -> None:
    db = tmp_path / "graph.db"
    graph = KnowledgeGraph(db)
    a = graph.add_fact("A", domain="allowed")
    b = graph.add_fact("secret", domain="other")
    graph.add_relation(a, b, "contradicts")
    packet = build_qualia_packet(run_id="r")
    result = project_ontology(db, packet=packet, domain="allowed", node_ids=[a])
    assert result["has_conflict"] is True
    assert result["status"] == "contradiction_review"
    assert result["relations"] == []
    assert "secret" not in str(result)


def test_missing_provenance_and_budget(tmp_path: Path) -> None:
    db = tmp_path / "graph.db"
    graph = KnowledgeGraph(db)
    a = graph.add_fact("A", domain="test")
    b = graph.add_fact("B", domain="test")
    graph.add_relation(a, b, "related_to")
    packet = build_qualia_packet(run_id="r")
    result = project_ontology(db, packet=packet, domain="test", node_ids=[a, b])
    assert result["relations"][0]["provenance"] == "missing_or_invalid"
    for _ in range(64):
        graph.add_relation(a, b, "related_to")
    with pytest.raises(ValueError):
        project_ontology(db, packet=packet, domain="test", node_ids=[a, b])
