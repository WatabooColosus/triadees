"""Bounded persistent metabolic observation; not a background service yet."""

import fcntl
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from metabolic_probe import AndroidMetabolicCoordinator

from triade.db import sqlite3
from triade.runtime.live_heartbeat import LiveHeartbeat

MAX_CYCLES = 10000


def tick(directory, transport):
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    db = root / "metabolic.sqlite3"
    # Kernel-managed lock is released on process exit. Never recover a live
    # cycle belonging to another invocation.
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "BUSY", "scope": "observe_only"}
        coordinator = AndroidMetabolicCoordinator(db, transport)
        coordinator._ensure_tables()
        recovered = coordinator.recovery.recover_interrupted_cycles()
        with sqlite3.connect(db) as con:
            count = con.execute("SELECT count(*) FROM metabolic_cycle").fetchone()[0]
        if count >= MAX_CYCLES:
            return {"status": "BLOCKED", "reason": "ledger_capacity"}
        result = coordinator.tick()
        if result.get("status") != "ok":
            return {"status": "BLOCKED", "reason": "cycle_failed"}
        with sqlite3.connect(db) as con:
            row = con.execute(
                "SELECT status,summary_json FROM metabolic_cycle WHERE cycle_id=?",
                (result["cycle_id"],),
            ).fetchone()
            summary = json.loads(row[1])
            stages = con.execute(
                "SELECT count(DISTINCT stage) FROM metabolic_signals "
                "WHERE cycle_id=? AND signal_status='completed'",
                (result["cycle_id"],),
            ).fetchone()[0]
            verified = con.execute(
                "SELECT count(*) FROM metabolic_receipts WHERE cycle_id=? "
                "AND stage='verify' AND status='passed'",
                (result["cycle_id"],),
            ).fetchone()[0]
        heartbeat = LiveHeartbeat(db).snapshot()
        ok = (
            row[0] == "completed"
            and stages == 7
            and verified == 2
            and summary.get("failed") == 0
            and heartbeat.get("status") == "healthy"
        )
        return {
            "status": "PASS" if ok else "BLOCKED",
            "scope": "observe_only",
            "cycle_id": result["cycle_id"],
            "recovered": [
                row["cycle_id"] for row in recovered if row["cycle_id"] is not None
            ],
            "verified_receipts": verified,
            "heartbeat": heartbeat,
            "continuous_service": False,
        }


def tick_json(directory, transport):
    """Java bridge: only the fixed device telemetry directory is used."""
    return json.dumps(tick(directory, transport))


def certify(cache, transport):
    with TemporaryDirectory(prefix="metabolic-continuity-", dir=cache) as directory:
        root = Path(directory)
        first = tick(root, transport)
        assert first["status"] == "PASS", first
        # A separately opened lock simulates contention from another caller.
        with (root / "metabolic.lock").open("ab") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert tick(root, transport)["status"] == "BUSY"
        db = root / "metabolic.sqlite3"
        with sqlite3.connect(db) as con:
            orphan = con.execute(
                "INSERT INTO metabolic_cycle(started_at,status,mode) "
                "VALUES('2020-01-01','running','observe_only')"
            ).lastrowid
        second = tick(root, transport)
        assert second["status"] == "PASS", second
        assert second["cycle_id"] > first["cycle_id"]
        assert orphan in second["recovered"]
        assert second["heartbeat"]["cycle"] == first["heartbeat"]["cycle"] + 1
        with sqlite3.connect(db) as con:
            rows = dict(con.execute("SELECT cycle_id,status FROM metabolic_cycle"))
            assert rows[first["cycle_id"]] == rows[second["cycle_id"]] == "completed"
            assert rows[orphan] == "interrupted"
            assert con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        return json.dumps(
            {
                "status": "PASS",
                "scope": "persistent_observation_reopened",
                "cycles": 2,
                "exclusive_lock": True,
                "interrupted_recovered": True,
                "heartbeat_persisted": True,
                "continuous_service": False,
            }
        )
