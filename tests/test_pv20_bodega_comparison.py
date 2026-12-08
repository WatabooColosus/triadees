"""Candidate-only persistence in the canonical Qualia storage table."""

import pytest

from triade.db import sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience
from triade.qualia.store import QualiaStore


def publish(bus, run_id, text, parent=None):
    return bus.publish_qualia_packet(
        NeuronExperience(
            run_id=run_id,
            mission="diagnóstico",
            source_type="runtime",
            observation=text,
            confidence=0.0,
        ),
        parent_packet_id=parent.id if parent else "",
        parent_run_id=parent.run_id if parent else "",
        ingest_learning=False,
    )


def test_comparison_is_recoverable_and_never_promoted(tmp_path):
    db = tmp_path / "qualia.db"
    bus = QualiaBus(db)
    first = publish(bus, "r1", "La prueba pasó.")
    second = publish(bus, "r2", "La prueba no pasó.", first)
    store = QualiaStore(db)
    receipt = store.record_crystal_comparison(second, [first])
    assert receipt["inserted"] is True
    assert receipt["status"] == "needs_review"
    assert receipt["promotion_status"] == "candidate"
    assert receipt["learning_admitted"] is False
    reopened = QualiaStore(db)
    repeat = reopened.record_crystal_comparison(second, [first])
    assert repeat["inserted"] is False
    assert repeat["content_sha256"] == receipt["content_sha256"]
    result = reopened.recover_crystal_comparison(
        receipt["candidate_id"], expected_digest=receipt["content_sha256"]
    )
    assert result["packet_ids"] == [second.id, first.id]
    assert result["contradiction_indications"] > 0
    assert result["identity_updated"] is False
    with sqlite3.connect(db) as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM qualia_storage_packets "
                "WHERE category='crystal_chain_comparison'"
            ).fetchone()[0]
            == 1
        )
        conn.execute(
            "UPDATE qualia_storage_packets SET content='altered' WHERE id=?",
            (receipt["candidate_id"],),
        )
    with pytest.raises(ValueError, match="altered"):
        reopened.recover_crystal_comparison(
            receipt["candidate_id"], expected_digest=receipt["content_sha256"]
        )
    with pytest.raises(ValueError, match="conflict"):
        reopened.record_crystal_comparison(second, [first])


def test_missing_stored_experience_rejected(tmp_path):
    db = tmp_path / "qualia.db"
    bus = QualiaBus(db)
    first = publish(bus, "r1", "primera")
    second = publish(bus, "r2", "segunda", first)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "DELETE FROM qualia_experiences WHERE id=?", (first.experience["id"],)
        )
    with pytest.raises(ValueError, match="stored experience mismatch"):
        QualiaStore(db).record_crystal_comparison(second, [first])
