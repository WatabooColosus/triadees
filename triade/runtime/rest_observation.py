"""Read-only, run-scoped view of the worker dispatch rest policy."""

from __future__ import annotations

import json
import math
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from triade.db import sqlite3


def read_worker_rest(
    db_path: str | Path, *, now: float | None = None
) -> dict[str, Any]:
    """Never infer model sleep or grant permission from a countdown."""
    unavailable: dict[str, Any] = {
        "status": "unavailable",
        "remaining_seconds": None,
        "scope": "worker_dispatch",
    }
    current = time.time() if now is None else now
    try:
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
            row = conn.execute(
                "SELECT value_json FROM worker_state WHERE key='worker_rest'"
            ).fetchone()
            if row is None:
                return unavailable
            sample = json.loads(row[0])
            run_ref = sample["run_ref"]
            owner = conn.execute(
                "SELECT status FROM worker_runs WHERE run_ref=?", (run_ref,)
            ).fetchone()
            if owner is None or owner[0] != "running":
                return {**unavailable, "status": "inactive"}
            observed = float(sample["observed_at_epoch"])
            interval = float(sample["interval_seconds"])
            remaining = float(sample["remaining_seconds"])
            if (
                not all(math.isfinite(x) for x in (observed, interval, remaining))
                or interval <= 0
                or not 0 <= remaining <= interval
                or current < observed
                or current - observed > interval + 10
            ):
                return {**unavailable, "status": "stale"}
            tasks = conn.execute(
                """SELECT COUNT(*) FROM autonomous_tasks
                WHERE worker_id=? AND status IN ('leased','running')""",
                (run_ref,),
            ).fetchone()
        left = max(0.0, remaining - (current - observed))
        resting = sample["state"] != "normal"
        return {
            **sample,
            "scope": "worker_dispatch",
            "status": "review_due" if resting and left == 0 else "observed",
            "remaining_seconds": round(left, 3),
            "leased_or_running_tasks": int(tasks[0]),
            "model_sleep_verified": False,
        }
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError):
        return unavailable
