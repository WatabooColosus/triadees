"""Atomic Qualia bundle publication against real SQLite."""

from pathlib import Path

import pytest

from triade.db import sqlite3
from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter
from triade.qualia.store import QualiaStore


def test_last_write_failure_rolls_back_entire_bundle(tmp_path: Path) -> None:
    db = tmp_path / "atomic.db"
    store = QualiaStore(db)
    bundle = QualiaRouter().route(
        NeuronExperience(run_id="r1", observation="synthetic observation")
    )
    with sqlite3.connect(db) as conn:
        conn.execute(
            """CREATE TRIGGER fail_storage BEFORE INSERT ON qualia_storage_packets
            BEGIN SELECT RAISE(ABORT, 'synthetic final write failure'); END"""
        )
    with pytest.raises(sqlite3.IntegrityError):
        store.persist_bundle(bundle)
    assert all(value == 0 for value in QualiaStore(db).counts("r1").values())
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TRIGGER fail_storage")
    store.persist_bundle(bundle)
    counts = QualiaStore(db).counts("r1")
    assert counts == {
        "qualia_experiences": 1,
        "qualia_signals": 1,
        "qualia_central_packets": 1,
        "qualia_storage_packets": 1,
        "qualia_states": 0,
    }


def test_retry_preserves_existing_bundle_on_failure(tmp_path: Path) -> None:
    db = tmp_path / "retry.db"
    store = QualiaStore(db)
    exp = NeuronExperience(run_id="r1", observation="original")
    first = QualiaRouter().route(exp)
    store.persist_bundle(first)
    original = store.counts("r1")
    with sqlite3.connect(db) as conn:
        conn.execute(
            """CREATE TRIGGER fail_storage BEFORE INSERT ON qualia_storage_packets
            BEGIN SELECT RAISE(ABORT, 'retry failure'); END"""
        )
    exp.observation = "changed"
    with pytest.raises(sqlite3.IntegrityError):
        store.persist_bundle(QualiaRouter().route(exp))
    reopened = QualiaStore(db)
    assert reopened.counts("r1") == original
    assert reopened.list_experiences("r1")[0]["observation"] == "original"


def test_foreign_bundle_cannot_replace_existing_id(tmp_path: Path) -> None:
    store = QualiaStore(tmp_path / "foreign.db")
    original = NeuronExperience(run_id="r1", observation="original")
    store.persist_bundle(QualiaRouter().route(original))
    foreign = NeuronExperience(id=original.id, run_id="r2", observation="foreign")
    with pytest.raises(ValueError, match="foreign"):
        store.persist_bundle(QualiaRouter().route(foreign))
    assert store.list_experiences("r1")[0]["observation"] == "original"
    assert all(value == 0 for value in store.counts("r2").values())


def test_inconsistent_part_is_rejected_before_writes(tmp_path: Path) -> None:
    store = QualiaStore(tmp_path / "scope.db")
    bundle = QualiaRouter().route(NeuronExperience(run_id="r1"))
    bundle.storage_packet.experience_id = "foreign"
    with pytest.raises(ValueError, match="inconsistent"):
        store.persist_bundle(bundle)
    assert all(value == 0 for value in store.counts().values())
