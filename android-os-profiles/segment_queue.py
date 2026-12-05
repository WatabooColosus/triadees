"""Isolated persistent per-turn segmentation queue; not wired to live chat."""

import json
import math
import struct
from contextlib import closing

from local_profiles import _connect, _owner
from memory_segments import segment_text
from semantic_memory import MODEL_SHA, digest, embed, unit

MAX_ROWS = 8192


def _schema(con):
    con.execute("""
        CREATE TABLE IF NOT EXISTS segment_lab(
            owner TEXT NOT NULL REFERENCES accounts(id),
            turn TEXT NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
            model_sha TEXT NOT NULL,
            source_sha TEXT NOT NULL,
            ordinal INTEGER NOT NULL,
            start_byte INTEGER NOT NULL,
            end_byte INTEGER NOT NULL,
            chunk_sha TEXT NOT NULL,
            vector BLOB,
            PRIMARY KEY(owner,turn,model_sha,ordinal))
    """)


def _source(con, owner, turn):
    row = con.execute(
        "SELECT t.question FROM turns t JOIN conversations c ON c.id=t.conversation "
        "WHERE t.id=? AND c.owner=? AND t.status='completed' "
        "AND NOT EXISTS (SELECT 1 FROM memory_excluded e WHERE e.turn=t.id)",
        (turn, owner),
    ).fetchone()
    return row[0] if row else None


def _enabled(con, owner):
    row = con.execute(
        "SELECT enabled FROM memory_auto_settings WHERE owner=?", (owner,)
    ).fetchone()
    return row is None or row[0] == 1


def _authorized(root, token, owner, permit):
    try:
        return permit is not None and permit.allowed() and _owner(root, token) == owner
    except PermissionError:
        return False


def _rows(con, owner, turn):
    return con.execute(
        "SELECT * FROM segment_lab WHERE owner=? AND turn=? AND model_sha=? "
        "ORDER BY ordinal",
        (owner, turn, MODEL_SHA),
    ).fetchall()


def _matches(row, span, source_sha):
    if (
        row["source_sha"] != source_sha
        or row["ordinal"] != span.ordinal
        or row["start_byte"] != span.start
        or row["end_byte"] != span.end
        or row["chunk_sha"] != span.sha256
    ):
        return False
    if not span.text.strip():
        return row["vector"] is None
    try:
        unit(struct.unpack("<768f", row["vector"]))
        return True
    except (ValueError, TypeError, struct.error):
        return False


def _progress(rows, spans, source_sha):
    valid = len(rows) <= len(spans) and all(
        _matches(row, span, source_sha) for row, span in zip(rows, spans)
    )
    if not valid:
        return {"status": "BLOCKED", "reason": "segment_integrity"}
    return {
        "status": "PASS" if len(rows) == len(spans) else "PARTIAL",
        "persisted": len(rows),
        "total": len(spans),
        "complete": len(rows) == len(spans),
        "source_sha256": source_sha,
    }


def _resources(transport):
    try:
        data = json.loads(str(transport.metabolicSensors()))
        ram, thermal = data.get("ram_available_mb"), data.get("thermal")
        return (
            type(ram) in (int, float)
            and math.isfinite(ram)
            and ram >= 1536
            and type(thermal) is int
            and 0 <= thermal < 3
        )
    except (AttributeError, TypeError, ValueError):
        return False


def step(root, token, turn, transport, permit):
    """Commit at most one verified segment, with no write lock during embedding."""
    owner = _owner(root, token)
    if not _authorized(root, token, owner, permit):
        return {"status": "PAUSED", "reason": "authorization"}
    with closing(_connect(root)) as con, con:
        _schema(con)
        source = _source(con, owner, turn)
        if source is None or not _enabled(con, owner):
            return {"status": "PAUSED", "reason": "source_or_consent"}
        if len(source.encode("utf-8")) <= 512:
            return {"status": "BLOCKED", "reason": "short_source"}
        try:
            spans = segment_text(source)
        except ValueError:
            return {"status": "BLOCKED", "reason": "source_policy"}
        source_sha = digest(source)
        rows = _rows(con, owner, turn)
        progress = _progress(rows, spans, source_sha)
        if progress["status"] != "PARTIAL":
            return progress
        span = spans[len(rows)]
    if not _resources(transport) or not _authorized(root, token, owner, permit):
        return {"status": "PAUSED", "reason": "resources_or_authorization"}
    vector = (
        struct.pack("<768f", *embed(transport, "document", span.text))
        if span.text.strip()
        else None
    )
    with closing(_connect(root)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        if (
            not _authorized(root, token, owner, permit)
            or not _enabled(con, owner)
            or _source(con, owner, turn) != source
        ):
            return {"status": "PAUSED", "reason": "source_or_authorization_changed"}
        rows = _rows(con, owner, turn)
        progress = _progress(rows, spans, source_sha)
        if progress["status"] != "PARTIAL" or len(rows) != span.ordinal:
            return progress
        used = con.execute(
            "SELECT count(*) FROM segment_lab WHERE owner=?", (owner,)
        ).fetchone()[0]
        if used >= MAX_ROWS:
            return {"status": "BLOCKED", "reason": "segment_capacity"}
        con.execute(
            "INSERT INTO segment_lab VALUES (?,?,?,?,?,?,?,?,?)",
            (
                owner,
                turn,
                MODEL_SHA,
                source_sha,
                span.ordinal,
                span.start,
                span.end,
                span.sha256,
                vector,
            ),
        )
        if not _authorized(root, token, owner, permit):
            con.rollback()
            return {"status": "PAUSED", "reason": "authorization_changed"}
        return _progress(_rows(con, owner, turn), spans, source_sha)


def clear(root, token):
    """Remove this laboratory's rows for the authenticated account only."""
    owner = _owner(root, token)
    with closing(_connect(root)) as con, con:
        _schema(con)
        return con.execute("DELETE FROM segment_lab WHERE owner=?", (owner,)).rowcount
