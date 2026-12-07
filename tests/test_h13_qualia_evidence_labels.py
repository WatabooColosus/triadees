"""Regression for historical confidence-only Qualia labels."""

from pathlib import Path

from triade.qualia.adapters import qualia_context_for_memory
from triade.qualia.contracts import CentralKnowledgePacket
from triade.qualia.store import QualiaStore


def test_legacy_label_is_downgraded_only_in_context(tmp_path: Path) -> None:
    db = tmp_path / "synthetic.db"
    store = QualiaStore(db_path=db)
    packet = CentralKnowledgePacket(
        run_id="r",
        confidence=1.0,
        status="verified_context",
        validation_need="verified_context_allowed",
        evidence_refs=["declared:not-verified"],
    )
    store.store_central_packet(packet)
    result = qualia_context_for_memory(db, run_id="r")
    assert result["status"] == "ok"
    context = result["central_knowledge_packets"][0]
    assert context["status"] == "hypothesis"
    assert context["validation_need"] == "verify_before_use"
    assert context["original_status"] == "verified_context"
    assert context["evidence_refs"] == packet.evidence_refs
    original = store.list_central_packets(run_id="r")[0]
    assert original["status"] == "verified_context"
    assert original["validation_need"] == "verified_context_allowed"
