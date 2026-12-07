"""Actual SQLite ledger checks for candidate budget review."""

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from triade.db import sqlite3 as canonical_sqlite3
from triade.metabolism.budget_review import review_budget
from triade.metabolism.contracts import ResourceBudget

NOW = datetime(2026, 12, 7, 22, tzinfo=UTC)


def database(tmp_path):
    db = tmp_path / "metabolism.db"
    migration = (
        Path(__file__).resolve().parents[1]
        / "triade/memory/migrations/032_metabolic_core.sql"
    )
    with sqlite3.connect(db) as conn:
        conn.executescript(migration.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO metabolic_cycle(cycle_id,started_at) VALUES(1,?),(2,?)",
            (NOW.isoformat(), NOW.isoformat()),
        )
    return db


def add(
    db,
    need,
    *,
    cycle=1,
    cpu=1.0,
    ram=100.0,
    duration=1000.0,
    stamp=NOW,
    stage="execute",
    status="success",
):
    with sqlite3.connect(db) as conn:
        conn.execute(
            """INSERT OR IGNORE INTO metabolic_needs
            (need_id,cycle_id,kind,created_at,status) VALUES(?,?,?,?,?)""",
            (need, cycle, "health_check", stamp.isoformat(), "completed"),
        )
        conn.execute(
            """INSERT INTO metabolic_receipts
            (receipt_id,cycle_id,need_id,stage,status,started_at,finished_at,
            cpu_seconds,ram_mb,duration_ms) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                f"{need}:{stage}:{status}",
                cycle,
                need,
                stage,
                status,
                stamp.isoformat(),
                stamp.isoformat(),
                cpu,
                ram,
                duration,
            ),
        )


def review(db, **kwargs):
    return review_budget(
        db,
        cycle_id=1,
        estimated=ResourceBudget(cpu_seconds_max=5, duration_seconds_max=5),
        as_of=NOW,
        **kwargs,
    )


def test_accumulated_cpu_budget(tmp_path):
    db = database(tmp_path)
    add(db, "a", cpu=14)
    add(db, "b", cpu=14)
    result = review(db)
    assert result["projected"]["cycle_cpu_seconds"] == 33
    assert "projected_limit_exceeded:cycle_cpu_seconds" in result["reasons"]
    assert result["execution_authorized"] is False


def test_global_cpu_all_task_kinds(tmp_path):
    db = database(tmp_path)
    add(db, "a", cycle=2, cpu=298)
    result = review(db)
    assert "projected_limit_exceeded:hour_cpu_seconds" in result["reasons"]
    assert result["recorded_cpu_seconds"] == 0


def test_rss_not_summed_or_peak(tmp_path):
    db = database(tmp_path)
    add(db, "a", ram=300)
    add(db, "b", ram=350)
    result = review(db)
    assert result["max_sampled_process_rss_mb"] == 350
    assert result["peak_ram_mb"] is None
    assert result["energy_joules"] is None
    assert result["status"] == "within_recorded_limits"
    assert result["execution_authorized"] is False


def test_zero_is_ambiguous(tmp_path):
    db = database(tmp_path)
    add(db, "a", cpu=0)
    assert "ambiguous_zero_measurement" in review(db)["reasons"]


def test_missing_receipt(tmp_path):
    db = database(tmp_path)
    add(db, "a", stage="verify")
    assert "unresolved_or_missing_execution_receipt" in review(db)["reasons"]


def test_old_receipt_outside_global_window(tmp_path):
    db = database(tmp_path)
    add(db, "a", cycle=2, cpu=400, stamp=NOW - timedelta(days=2))
    assert review(db)["recorded_day_cpu_seconds"] == 0


def test_missing_database_not_created(tmp_path):
    db = tmp_path / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        review(db)
    assert not db.exists()


def test_read_only_and_duplicate_receipt(tmp_path):
    db = database(tmp_path)
    add(db, "a")
    add(db, "a", status="error")
    before = db.read_bytes()
    result = review(db)
    assert "duplicate_execution_receipt" in result["reasons"]
    assert db.read_bytes() == before


def test_recent_other_cycle_missing_receipt(tmp_path):
    db = database(tmp_path)
    add(db, "other", cycle=2, stage="verify")
    result = review(db)
    assert result["status"] == "review_required"
    assert "unresolved_or_missing_execution_receipt" in result["reasons"]


def test_old_running_need_still_requires_review(tmp_path):
    db = database(tmp_path)
    add(db, "other", cycle=2, stage="verify", stamp=NOW - timedelta(days=2))
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE metabolic_needs SET status='running'")
    assert "unresolved_or_missing_execution_receipt" in review(db)["reasons"]


def test_old_completed_need_outside_window(tmp_path):
    db = database(tmp_path)
    add(db, "other", cycle=2, stage="verify", stamp=NOW - timedelta(days=2))
    assert "unresolved_or_missing_execution_receipt" not in review(db)["reasons"]


def test_malformed_other_cycle_timestamp_requires_review(tmp_path):
    db = database(tmp_path)
    add(db, "other", cycle=2, stage="verify")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE metabolic_needs SET created_at='invalid'")
    assert "unresolved_or_missing_execution_receipt" in review(db)["reasons"]


def test_review_releases_canonical_connection(tmp_path):
    db = database(tmp_path)
    add(db, "a")
    before = canonical_sqlite3.connection_metrics()
    review(db)
    after = canonical_sqlite3.connection_metrics()
    assert after["opened_total"] >= before["opened_total"] + 1
    assert after["closed_total"] >= before["closed_total"] + 1
