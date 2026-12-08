"""Opt-in client-side admission for a shared local inference engine."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from triade.db import sqlite3


@contextmanager
def inference_turn(db_path: str | Path) -> Iterator[bool]:
    """Hold a separate SQLite writer lock for the duration of a client call.

    No time-based takeover, no writes to the cognitive database, no queue.
    This coordinates cooperative clients sharing the same database path.
    It does not establish server-side cancellation or inference completion.
    """
    db = Path(db_path).resolve()
    lock_path = db.with_name(db.name + ".inference-lock.sqlite3")
    conn = None
    acquired = False
    try:
        try:
            conn = sqlite3.connect(str(lock_path), timeout=0.0)
            conn.execute("BEGIN IMMEDIATE")
            acquired = True
        except (OSError, sqlite3.Error):
            acquired = False
        yield acquired
    finally:
        if conn is not None:
            conn.close()
