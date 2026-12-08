"""Opt-in client-side admission for a shared local inference engine."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from pathlib import Path

from triade.db import sqlite3

_FOREGROUND: ContextVar[bool] = ContextVar("foreground_inference", default=False)


@contextmanager
def foreground_inference() -> Iterator[None]:
    """Mark a trusted synchronous caller as interactive, not privileged."""
    token = _FOREGROUND.set(True)
    try:
        yield
    finally:
        _FOREGROUND.reset(token)


@contextmanager
def _writer_turn(path: Path, timeout: float) -> Iterator[bool]:
    conn = None
    acquired = False
    try:
        try:
            conn = sqlite3.connect(str(path), timeout=timeout)
            conn.execute("BEGIN IMMEDIATE")
            acquired = True
        except (OSError, sqlite3.Error):
            acquired = False
        yield acquired
    finally:
        if conn is not None:
            conn.close()


@contextmanager
def inference_turn(db_path: str | Path) -> Iterator[bool]:
    """Prefer waiting foreground calls without preempting current inference.

    A foreground caller holds the admission gate while waiting briefly for
    the inference lock. Background callers never wait. Both locks are
    separate from cognitive storage and automatically released on close.
    Cooperative local clients must share the same database path.
    """
    db = Path(db_path).resolve()
    lock_path = db.with_name(db.name + ".inference-lock.sqlite3")
    gate_path = db.with_name(db.name + ".inference-admission.sqlite3")
    interactive = _FOREGROUND.get()
    deadline = time.monotonic() + (2.0 if interactive else 0.0)
    with ExitStack() as turn:
        with _writer_turn(
            gate_path, max(0.0, deadline - time.monotonic())
        ) as gate:
            if not gate:
                yield False
                return
            acquired = turn.enter_context(
                _writer_turn(lock_path, max(0.0, deadline - time.monotonic()))
            )
        yield acquired
