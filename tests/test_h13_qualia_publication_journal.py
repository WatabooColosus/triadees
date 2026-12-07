"""Opt-in publication recovery using real SQLite, without learner dispatch."""

from pathlib import Path

import pytest

from triade.db import sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience
from triade.qualia.publication_journal import recover_publications


def test_reopen_snapshot_and_learning_intent(tmp_path: Path) -> None:
    db = tmp_path / "recover.db"
    bus = QualiaBus(db)
    experience = NeuronExperience(
        run_id="r1", observation="synthetic", proposed_learning="candidate lesson"
    )
    packet = bus.publish_qualia_packet(experience, defer_learning=True)
    rows = recover_publications(db, run_id="r1")
    assert len(rows) == 1
    assert rows[0]["packet"] == packet.to_dict()
    assert rows[0]["learning_intent"]["source_ref"] == f"qualia:{experience.id}"
    assert rows[0]["execution_authorized"] is False
    assert rows[0]["promotion_allowed"] is False
    assert recover_publications(db, run_id="foreign") == []


def test_duplicate_publication_rolls_back(tmp_path: Path) -> None:
    db = tmp_path / "retry.db"
    bus = QualiaBus(db)
    exp = NeuronExperience(run_id="r1", observation="synthetic")
    original = bus.publish_qualia_packet(exp, defer_learning=True)
    counts = bus.store.counts("r1")
    with pytest.raises(sqlite3.IntegrityError):
        bus.publish_qualia_packet(exp, defer_learning=True)
    assert bus.store.counts("r1") == counts
    assert len(bus.continuity.get_history()) == 1
    assert recover_publications(db, run_id="r1")[0]["packet"]["id"] == original.id


def test_tampered_publication_rejected(tmp_path: Path) -> None:
    db = tmp_path / "tamper.db"
    bus = QualiaBus(db)
    bus.publish_qualia_packet(
        NeuronExperience(run_id="r1"), defer_learning=True
    )
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE qualia_candidate_publications SET payload = '{}'")
    with pytest.raises(ValueError, match="integrity"):
        recover_publications(db, run_id="r1")


def test_missing_anchor_rejected(tmp_path: Path) -> None:
    db = tmp_path / "anchor.db"
    bus = QualiaBus(db)
    bus.publish_qualia_packet(
        NeuronExperience(run_id="r1"), defer_learning=True
    )
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM experience_continuity")
    with pytest.raises(ValueError, match="anchor"):
        recover_publications(db, run_id="r1")
