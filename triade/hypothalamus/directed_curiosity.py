"""Operational curiosity derived from real Qualia review needs."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
from typing import Any

from triade.db import sqlite3
from triade.qualia.research_needs import next_refresh_need
from triade.runtime.rest_observation import read_worker_rest


def assess_curiosity(
    need: dict[str, Any] | None, rest: dict[str, Any]
) -> dict[str, Any]:
    """Provide a planning hint, not an emotional score or execution authority."""
    observed = rest.get("status") in {"observed", "review_due"}
    pressure = observed and rest.get("state") in {
        "critical",
        "degraded",
        "observe_only",
        "recovering",
    }
    result = {
        "state": "no_need",
        "need": need,
        "resource_state_observed": observed,
        "research_authorized": False,
        "promotion_allowed": False,
        "scope": "temporal_educational_review",
    }
    if need is not None:
        result["state"] = "deferred_pressure" if pressure else "review_candidate"
    return result


def observe_curiosity(db_path: str | Path) -> dict[str, Any]:
    """Read only, with a bounded VM budget and no model or network requests."""
    try:
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as conn:
            remaining = 50

            def limit() -> int:
                nonlocal remaining
                remaining -= 1
                return int(remaining <= 0)

            conn.set_progress_handler(limit, 1000)
            need = next_refresh_need(conn)
        return assess_curiosity(need, read_worker_rest(db_path))
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return {
            "state": "unavailable",
            "need": None,
            "resource_state_observed": False,
            "research_authorized": False,
            "promotion_allowed": False,
            "scope": "temporal_educational_review",
        }
