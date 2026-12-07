"""Transaction boundary for the original unified Qualia publication."""

from pathlib import Path

import pytest

from triade.db import sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience


@pytest.mark.parametrize(
    "trigger",
    [
        (
            "CREATE TRIGGER fail_state BEFORE INSERT ON qualia_states "
            "BEGIN SELECT RAISE(ABORT, 'state failed'); END"
        ),
        (
            "CREATE TRIGGER fail_anchor BEFORE INSERT ON experience_continuity "
            "BEGIN SELECT RAISE(ABORT, 'anchor failed'); END"
        ),
    ],
)
def test_publication_rolls_back_on_late_failure(tmp_path: Path, trigger: str) -> None:
    db = tmp_path / "atomic-packet.db"
    bus = QualiaBus(db)
    with sqlite3.connect(db) as conn:
        conn.execute(trigger)
    with pytest.raises(sqlite3.IntegrityError):
        bus.publish_qualia_packet(
            NeuronExperience(run_id="r1", observation="synthetic"),
            ingest_learning=False,
        )
    reopened = QualiaBus(db)
    assert all(value == 0 for value in reopened.store.counts("r1").values())
    assert reopened.continuity.get_history() == []


def test_state_and_anchor_commit_together(tmp_path: Path) -> None:
    db = tmp_path / "complete.db"
    bus = QualiaBus(db)
    packet = bus.publish_qualia_packet(
        NeuronExperience(run_id="r1", observation="synthetic", confidence=0.8),
        ingest_learning=False,
    )
    reopened = QualiaBus(db)
    assert all(value == 1 for value in reopened.store.counts("r1").values())
    assert reopened.continuity.get_history(packet_id=packet.id)[0]["run_id"] == "r1"
    state = reopened.store.latest_state("r1")
    assert state is not None
    assert state["confidence"] == packet.metadata["state"]["confidence"]


def test_foreign_continuity_is_rejected(tmp_path: Path) -> None:
    bus = QualiaBus(
        tmp_path / "main.db",
        continuity=ContinuityEngine(tmp_path / "foreign.db"),
    )
    with pytest.raises(ValueError, match="share a persistent database"):
        bus.publish_qualia_packet(
            NeuronExperience(run_id="r1", observation="synthetic"),
            ingest_learning=False,
        )
    assert all(value == 0 for value in bus.store.counts().values())
