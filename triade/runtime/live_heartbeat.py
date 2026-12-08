"""Heartbeat operacional ligero; nunca invoca modelos ni red."""

from __future__ import annotations

import os
import time
from contextlib import closing
from pathlib import Path
from typing import Any

import psutil  # type: ignore[import-untyped]

from triade.db import sqlite3


class LiveHeartbeat:
    def __init__(self, db_path: str | Path = "triade/memory/triade.db") -> None:
        self.db_path = Path(db_path)
        self.started_monotonic = time.monotonic()
        self.cycle = 0
        self._ensure_table()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=2.0)
        conn.execute("PRAGMA busy_timeout=2000")
        return conn

    def _ensure_table(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS live_runtime_heartbeat (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), cycle INTEGER NOT NULL,
                wall_timestamp REAL NOT NULL, monotonic_timestamp REAL NOT NULL,
                duration_ms REAL NOT NULL, pid INTEGER NOT NULL, ram_available_mb REAL NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""
            )

    def pulse(self) -> dict[str, Any]:
        started = time.monotonic()
        memory = psutil.virtual_memory()
        wall = time.time()
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                """INSERT INTO live_runtime_heartbeat
                (singleton,cycle,wall_timestamp,monotonic_timestamp,duration_ms,pid,ram_available_mb)
                VALUES(1,?,?,?,?,?,?) ON CONFLICT(singleton) DO UPDATE SET
                cycle=live_runtime_heartbeat.cycle+1,wall_timestamp=excluded.wall_timestamp,
                monotonic_timestamp=excluded.monotonic_timestamp,duration_ms=excluded.duration_ms,
                pid=excluded.pid,ram_available_mb=excluded.ram_available_mb,updated_at=CURRENT_TIMESTAMP
                RETURNING cycle""",
                (
                    1,
                    wall,
                    started,
                    0.0,
                    os.getpid(),
                    memory.available / 1024 / 1024,
                ),
            ).fetchone()
            cycle = int(row[0])
            self.cycle = cycle
        duration_ms = (time.monotonic() - started) * 1000.0
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "UPDATE live_runtime_heartbeat SET duration_ms=? WHERE singleton=1 AND cycle=?",
                (duration_ms, cycle),
            )
        return {
            "event": "heartbeat",
            "cycle": cycle,
            "duration_ms": duration_ms,
            "uptime_seconds": time.monotonic() - self.started_monotonic,
            "ram_available_mb": memory.available / 1024 / 1024,
            "llm_invocations": 0,
        }

    @staticmethod
    def record_observation(conn, ram_available_mb: float) -> int:
        """Borrow the task transaction; the caller owns commit and rollback."""
        import math

        if (
            type(ram_available_mb) not in (int, float)
            or not math.isfinite(ram_available_mb)
            or ram_available_mb < 0
        ):
            raise ValueError("invalid observation RAM")
        row = conn.execute(
            """INSERT INTO live_runtime_heartbeat
            (singleton,cycle,wall_timestamp,monotonic_timestamp,duration_ms,pid,ram_available_mb)
            VALUES(1,1,?,?,?,?,?) ON CONFLICT(singleton) DO UPDATE SET
            cycle=live_runtime_heartbeat.cycle+1,wall_timestamp=excluded.wall_timestamp,
            monotonic_timestamp=excluded.monotonic_timestamp,duration_ms=excluded.duration_ms,
            pid=excluded.pid,ram_available_mb=excluded.ram_available_mb,updated_at=CURRENT_TIMESTAMP
            RETURNING cycle""",
            (time.time(), time.monotonic(), 0.0, os.getpid(), ram_available_mb),
        ).fetchone()
        return int(row[0])

    def snapshot(self) -> dict[str, Any]:
        with closing(self._connect()) as conn, conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM live_runtime_heartbeat WHERE singleton=1"
            ).fetchone()
        if row is None:
            return {"status": "not_started"}
        payload = dict(row)
        payload["heartbeat_age_ms"] = max(
            0.0, (time.time() - float(row["wall_timestamp"])) * 1000.0
        )
        payload["status"] = (
            "healthy" if payload["heartbeat_age_ms"] < 15_000 else "stalled"
        )
        payload["llm_invocations"] = 0
        return payload
