"""Synthetic regression for historical Qualia comparison."""

from pathlib import Path

import pytest

from triade.qualia.contracts import NeuronExperience
from triade.qualia.historical_contrast import contrast_history
from triade.qualia.store import QualiaStore


def _experience(
    run: str, text: str, stamp: str, mission: str = "test mission"
) -> NeuronExperience:
    return NeuronExperience(
        run_id=run,
        mission=mission,
        neuron_id="synthetic-neuron",
        source="synthetic-test",
        observation=text,
        evidence_refs=["declared:shared", f"declared:{run}"],
        created_at=stamp,
    )


def test_persisted_contrast_after_reopen(tmp_path: Path) -> None:
    db = tmp_path / "history.db"
    store = QualiaStore(db_path=db)
    old = _experience("r1", "A", "2026-12-01T00:00:00+00:00")
    changed = _experience("r2", "B", "2026-12-02T00:00:00+00:00")
    current = _experience("r3", "A", "2026-12-03T00:00:00+00:00")
    for exp in (old, changed, current):
        store.store_experience(exp)
    before = store.list_experiences(limit=10)
    result = contrast_history(
        db,
        current_run_id=current.run_id,
        current_experience_id=current.id,
        history=[(changed.run_id, changed.id), (old.run_id, old.id)],
    )
    assert [r["comparison"] for r in result["comparisons"]] == [
        "same_recorded_content",
        "changed_recorded_content",
    ]
    assert all(r["semantic_relation"] == "not_assessed" for r in result["comparisons"])
    assert result["comparisons"][0]["shared_declared_refs"] == 1
    assert result["verified"] is False
    assert result["promotion_allowed"] is False
    assert QualiaStore(db_path=db).list_experiences(limit=10) == before


def test_invalid_history_fails_closed(tmp_path: Path) -> None:
    db = tmp_path / "history.db"
    store = QualiaStore(db_path=db)
    old = _experience("r1", "A", "2026-12-01T00:00:00+00:00", mission="other")
    current = _experience("r2", "A", "2026-12-02T00:00:00+00:00")
    future = _experience("r3", "B", "2026-12-03T00:00:00+00:00")
    for exp in (old, current, future):
        store.store_experience(exp)
    for history in (
        [("wrong", old.id)],
        [(old.run_id, old.id)],
        [(current.run_id, current.id)],
        [(future.run_id, future.id)],
        [],
    ):
        with pytest.raises(ValueError):
            contrast_history(
                db,
                current_run_id=current.run_id,
                current_experience_id=current.id,
                history=history,
            )
