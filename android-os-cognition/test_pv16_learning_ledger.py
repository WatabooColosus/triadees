"""Synthetic receipts exercise storage contracts, not real inference."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pv16_learning_ledger import BACKEND, record, recover
from pv16_native_comparison import MODEL_SHA, UNKNOWN, protocol
from teaching_receipt_candidate import digest


def fixture(*, improved: bool) -> dict:
    plan = protocol()
    cases = {case["case_id"]: case for case in plan["cases"]}
    rows = []
    for trial in plan["trials"]:
        expected = cases[trial["case_id"]]["expected"]
        actual = expected if improved and trial["condition"] == "compact" else UNKNOWN
        rows.append(
            {
                "trial_id": trial["trial_id"],
                "ok": True,
                "actual": actual,
                "tokens": 1,
                "prompt_tokens": 20,
                "duration_ns": 1000,
            }
        )
    return {
        "model_sha256": MODEL_SHA,
        "backend": BACKEND,
        "protocol_sha256": digest(plan),
        "rows": rows,
    }


class LedgerTests(unittest.TestCase):
    def test_recovery_both_outcomes(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            db = Path(root) / "lab.db"
            for improved in (False, True):
                receipt = fixture(improved=improved)
                candidate = str(improved)
                anchor = record(
                    db,
                    profile="lab",
                    candidate=candidate,
                    receipt=receipt,
                    expected_anchor=digest(receipt),
                )
                result = recover(
                    db,
                    profile="lab",
                    candidate=candidate,
                    expected_envelope_anchor=anchor,
                )
                self.assertEqual(
                    result["assessment"]["decision"],
                    "candidate_only" if improved else "not_admitted",
                )
                self.assertEqual(result["formadora"], "offline_recomputed")
                self.assertEqual(result["central"], "not_authorized")
                self.assertEqual(result["cristal"], "not_promoted")
                self.assertFalse(result["learning_admitted"])
                self.assertFalse(result["capture_authenticated"])
                self.assertFalse(result["production_activated"])

    def test_duplicate_scope_and_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            db = Path(root) / "lab.db"
            receipt = fixture(improved=False)
            anchor = record(
                db,
                profile="lab",
                candidate="one",
                receipt=receipt,
                expected_anchor=digest(receipt),
            )
            with self.assertRaises(sqlite3.IntegrityError):
                record(
                    db,
                    profile="lab",
                    candidate="one",
                    receipt=receipt,
                    expected_anchor=digest(receipt),
                )
            for profile, candidate, key in (
                ("other", "one", anchor),
                ("lab", "other", anchor),
                ("lab", "one", "0" * 64),
            ):
                with self.assertRaises(ValueError):
                    recover(
                        db,
                        profile=profile,
                        candidate=candidate,
                        expected_envelope_anchor=key,
                    )
            with closing(sqlite3.connect(db)) as conn, conn:
                raw = conn.execute("SELECT envelope FROM pv16_comparisons").fetchone()[
                    0
                ]
                envelope = json.loads(raw)
                envelope["receipt"]["rows"][0]["actual"] = "altered"
                conn.execute(
                    "UPDATE pv16_comparisons SET envelope = ?", (json.dumps(envelope),)
                )
            with self.assertRaises(ValueError):
                recover(
                    db, profile="lab", candidate="one", expected_envelope_anchor=anchor
                )

    def test_incomplete_or_unanchored_receipt_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            db = Path(root) / "lab.db"
            receipt = fixture(improved=False)
            with self.assertRaises(ValueError):
                record(
                    db,
                    profile="lab",
                    candidate="one",
                    receipt=receipt,
                    expected_anchor="0" * 64,
                )
            receipt["rows"].pop()
            with self.assertRaises(ValueError):
                record(
                    db,
                    profile="lab",
                    candidate="one",
                    receipt=receipt,
                    expected_anchor=digest(receipt),
                )
            self.assertFalse(db.exists())


if __name__ == "__main__":
    unittest.main()
