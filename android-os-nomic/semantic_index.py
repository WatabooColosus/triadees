"""Experimental per-account Nomic vector index; no embedding model is bundled.

Callers must authenticate the owner, authorize the source and verify the model
artifact before using this internal storage primitive. No synthetic fallback.
"""

import math
import re
import sqlite3
import struct
from contextlib import closing
from pathlib import Path

DIMENSION = 768
MAX_ROWS = 4096


def _sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("Expected lowercase SHA-256")
    return value


def _unit(vector):
    values = tuple(float(v) for v in vector)
    if len(values) != DIMENSION or not all(math.isfinite(v) for v in values):
        raise ValueError("Invalid embedding")
    norm = math.hypot(*values)
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError("Invalid embedding norm")
    return tuple(v / norm for v in values)


def _key(value):
    if not isinstance(value, str) or not value or len(value) > 256:
        raise ValueError("Invalid identifier")
    return value


class SemanticIndex:
    def __init__(self, root):
        self.path = Path(root) / "semantic-lab.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as con, con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS vectors(
                    owner TEXT NOT NULL,
                    source TEXT NOT NULL,
                    model_sha TEXT NOT NULL,
                    text_sha TEXT NOT NULL,
                    vector BLOB NOT NULL,
                    PRIMARY KEY(owner, source, model_sha)
                )
            """)

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def store(self, owner, source, model_sha, text_sha, vector):
        owner, source = _key(owner), _key(source)
        model_sha, text_sha = _sha(model_sha), _sha(text_sha)
        packed = struct.pack("<768f", *_unit(vector))
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            exists = con.execute(
                "SELECT 1 FROM vectors WHERE owner=? AND source=? AND model_sha=?",
                (owner, source, model_sha),
            ).fetchone()
            count = con.execute(
                "SELECT count(*) FROM vectors WHERE owner=?", (owner,)
            ).fetchone()[0]
            if not exists and count >= MAX_ROWS:
                raise RuntimeError(
                    "Index capacity reached; explicit maintenance required"
                )
            con.execute(
                "INSERT OR REPLACE INTO vectors VALUES (?,?,?,?,?)",
                (owner, source, model_sha, text_sha, packed),
            )

    def recall(self, owner, model_sha, vector, limit=5):
        owner, model_sha = _key(owner), _sha(model_sha)
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("Invalid recall limit")
        query = _unit(vector)
        with closing(self._connect()) as con:
            rows = con.execute(
                "SELECT source,text_sha,vector FROM vectors WHERE owner=? AND model_sha=?",
                (owner, model_sha),
            )
            ranked = []
            for source, text_sha, packed in rows:
                candidate = _unit(struct.unpack("<768f", packed))
                score = max(
                    -1.0, min(1.0, math.fsum(a * b for a, b in zip(query, candidate)))
                )
                ranked.append({"source": source, "text_sha": text_sha, "score": score})
        return sorted(ranked, key=lambda r: (-r["score"], r["source"]))[:limit]

    def remove(self, owner, source):
        with closing(self._connect()) as con, con:
            return con.execute(
                "DELETE FROM vectors WHERE owner=? AND source=?",
                (_key(owner), _key(source)),
            ).rowcount
