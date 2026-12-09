"""Read-only observation for the existing Android heartbeat; no generation."""

import json
from pathlib import Path

from pv31_native_curriculum import STEPS, _contract, _encode, _intent, _path, _read
from pv33_activity_gate import assess

from triade.db import sqlite3


def observe(directory, host):
    base = {
        "scope": "resident_education_readiness",
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "production": False,
        "persistent_turn_started": False,
    }
    advisory = assess(host, "education")
    if advisory["status"] != "REVIEW_READY":
        return {**base, "status": "PAUSED", "reason": advisory["reason"]}
    try:
        root = Path(directory).absolute()
        if root.is_symlink() or root.resolve() != root:
            raise ValueError("invalid education directory")
        path = root / "native-curriculum.sqlite3"
        if path.is_symlink():
            raise ValueError("invalid education database")
        completed = 0
        pending = None
        if path.exists():
            with sqlite3.connect(
                _path(root).as_uri() + "?mode=ro", uri=True, timeout=0.25
            ) as conn:
                conn.execute("BEGIN")
                contract = _contract()
                if conn.execute("SELECT record FROM curriculum_contract").fetchone() != (
                    _encode(contract),
                ):
                    raise ValueError("curriculum contract mismatch")
                completed = len(_read(conn))
                pending = conn.execute(
                    "SELECT idx,digest FROM curriculum_intent WHERE singleton=1"
                ).fetchone()
                if pending is not None and (
                    completed >= len(STEPS)
                    or pending != (completed, _intent(completed, contract))
                ):
                    raise ValueError("invalid pending intent")
        if assess(host, "education")["status"] != "REVIEW_READY":
            return {**base, "status": "PAUSED", "reason": "admission_changed"}
        return {
            **base,
            "status": "BLOCKED" if pending else "OBSERVED",
            "reason": "unresolved_turn_intent" if pending else "readiness_only",
            "completed": completed,
            "total": len(STEPS),
            "metabolic_observation": advisory["metabolic_observation"],
            "owner_reservation_required": True,
        }
    except Exception:  # noqa: BLE001 - observation must not mutate or recover implicitly
        return {**base, "status": "BLOCKED", "reason": "curriculum_unavailable"}


def observe_json(directory, host):
    return json.dumps(observe(str(directory), host), sort_keys=True, allow_nan=False)
