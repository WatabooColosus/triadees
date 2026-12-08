"""Isolated prospective education ledger for the deterministic echo benchmark.

A session records measured callable outputs; it cannot attest native execution,
authorize a lesson, promote a neuron, or establish causal learning.
"""

import json
from pathlib import Path
from uuid import uuid4

from echo_evaluation import compare_echo_scores, evaluate_echo_detector

from triade.db import sqlite3
from triade.neurons.curriculum import operational_curriculum


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class EchoEducationLedger:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        with sqlite3.connect(db_path) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS echo_lab_sessions (
                session_id TEXT PRIMARY KEY,
                phase TEXT NOT NULL CHECK(phase IN ('baseline','prepared','measured')),
                baseline_json TEXT NOT NULL,
                curriculum_json TEXT,
                post_json TEXT,
                comparison_json TEXT,
                CHECK (
                    (phase='baseline' AND curriculum_json IS NULL
                     AND post_json IS NULL AND comparison_json IS NULL)
                    OR (phase='prepared' AND curriculum_json IS NOT NULL
                        AND post_json IS NULL AND comparison_json IS NULL)
                    OR (phase='measured' AND curriculum_json IS NOT NULL
                        AND post_json IS NOT NULL AND comparison_json IS NOT NULL)
                )
            )""")

    def start(self, detector):
        baseline = evaluate_echo_detector(detector)
        session_id = uuid4().hex
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO echo_lab_sessions "
                "(session_id,phase,baseline_json) VALUES (?,'baseline',?)",
                (session_id, _encode(baseline)),
            )
        return session_id

    def read(self, session_id):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT phase,baseline_json,curriculum_json,post_json,comparison_json "
                "FROM echo_lab_sessions WHERE session_id=?",
                (session_id,),
            ).fetchone()
        if row is None:
            raise ValueError("unknown education session")
        return {
            "session_id": session_id,
            "phase": row[0],
            **{
                name: json.loads(value) if value is not None else None
                for name, value in zip(
                    ("baseline", "curriculum", "post", "comparison"),
                    row[1:],
                    strict=True,
                )
            },
            "scope": "synthetic_echo_lab",
            "learning_demonstrated": False,
            "promotion_allowed": False,
            "execution_authorized": False,
        }

    def prepare(self, session_id):
        curriculum = operational_curriculum("response_echo")
        session = self.read(session_id)
        ids = [row["case_id"] for row in session["baseline"]["outcomes"]]
        if ids != curriculum["held_out_case_ids"]:
            raise ValueError("curriculum evaluation mismatch")
        with sqlite3.connect(self.db_path) as conn:
            updated = conn.execute(
                "UPDATE echo_lab_sessions SET phase='prepared',curriculum_json=? "
                "WHERE session_id=? AND phase='baseline'",
                (_encode(curriculum), session_id),
            )
            if updated.rowcount != 1:
                raise ValueError("baseline required before curriculum preparation")
        return self.read(session_id)

    def measure(self, session_id, detector):
        session = self.read(session_id)
        if session["phase"] != "prepared":
            raise ValueError("prepared curriculum required before measurement")
        post = evaluate_echo_detector(detector)
        comparison = compare_echo_scores(session["baseline"], post)
        with sqlite3.connect(self.db_path) as conn:
            updated = conn.execute(
                "UPDATE echo_lab_sessions SET phase='measured',post_json=?,comparison_json=? "
                "WHERE session_id=? AND phase='prepared'",
                (_encode(post), _encode(comparison), session_id),
            )
            if updated.rowcount != 1:
                raise ValueError("education session changed during measurement")
        return self.read(session_id)
