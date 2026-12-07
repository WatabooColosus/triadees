"""Exact source replay, without evaluating or promoting any learning."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from triade.db import sqlite3
from triade.learning.pipeline import LearningPipeline


def ingest(pipe: LearningPipeline, **overrides):
    args = {
        "content": "synthetic lesson",
        "source_type": "qualia_bus",
        "source_ref": "qualia:synthetic-experience",
        "domain": "synthetic",
        "risk_level": "low",
        "exact_qualia_source": True,
    }
    return pipe.ingest(**(args | overrides))


def test_exact_replay_after_reopen(tmp_path: Path) -> None:
    db = tmp_path / "learning.db"
    first = ingest(LearningPipeline(db_path=db))
    second = ingest(LearningPipeline(db_path=db))
    assert second["candidate_id"] == first["candidate_id"]
    assert second["deduplicated"] is True
    assert second["status"] == "candidate"


def test_concurrent_exact_replay(tmp_path: Path) -> None:
    db = tmp_path / "concurrent.db"
    pipe = LearningPipeline(db_path=db)
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(ingest, pipe) for _ in range(8)]
        results = [future.result(timeout=30) for future in futures]
    assert len({result["candidate_id"] for result in results}) == 1
    with sqlite3.connect(db) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM learning_queue WHERE source_ref = ?",
            ("qualia:synthetic-experience",),
        ).fetchone()[0]
    assert count == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"content": "changed lesson"},
        {"domain": "foreign"},
        {"risk_level": "high"},
    ],
)
def test_conflicting_reuse_rejected(tmp_path: Path, overrides) -> None:
    pipe = LearningPipeline(db_path=tmp_path / "conflict.db")
    first = ingest(pipe)
    with pytest.raises(ValueError, match="conflicting"):
        ingest(pipe, **overrides)
    assert ingest(pipe)["candidate_id"] == first["candidate_id"]


def test_distinct_sources_do_not_alias_same_text(tmp_path: Path) -> None:
    pipe = LearningPipeline(db_path=tmp_path / "distinct.db")
    a = ingest(pipe)
    b = ingest(pipe, source_ref="qualia:another-experience")
    assert a["candidate_id"] != b["candidate_id"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"source_type": "conversation"},
        {"source_ref": None},
        {"source_ref": "qualia:"},
    ],
)
def test_invalid_source_rejected(tmp_path: Path, overrides) -> None:
    pipe = LearningPipeline(db_path=tmp_path / "invalid.db")
    with pytest.raises(ValueError, match="exact Qualia"):
        ingest(pipe, **overrides)
