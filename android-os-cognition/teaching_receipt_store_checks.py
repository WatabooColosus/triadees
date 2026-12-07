"""Real subprocess and SQLite checks using synthetic response fixtures only."""

import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from teaching_receipt_candidate_checks import MODEL_SHA, receipt
from teaching_receipt_store_candidate import reopen_receipt, save_receipt


class StoreChecks(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Path(self.folder.name) / "synthetic.db"
        self.args = {
            "profile": "lab-A",
            "candidate": "candidate-1",
            "model_sha": MODEL_SHA,
        }

    def test_child_write_parent_reopen(self):
        script = (
            "import sys; from pathlib import Path; "
            "from teaching_receipt_candidate_checks import receipt, MODEL_SHA; "
            "from teaching_receipt_store_candidate import save_receipt; "
            "print(save_receipt(Path(sys.argv[1]), profile='lab-A', "
            "candidate='candidate-1', receipt=receipt(), model_sha=MODEL_SHA))"
        )
        child = subprocess.run(
            [sys.executable, "-c", script, str(self.db)],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        result = reopen_receipt(
            self.db, expected_anchor=child.stdout.strip(), **self.args
        )
        self.assertEqual(result["trials"], 48)
        self.assertEqual(
            result["scores"], {"baseline": 8, "lesson": 16, "irrelevant": 8}
        )
        self.assertFalse(result["competence_certified"])
        self.assertFalse(result["production_activated"])

    def test_duplicate_rejected_and_original_preserved(self):
        anchor = save_receipt(self.db, receipt=receipt(), **self.args)
        with self.assertRaises(sqlite3.IntegrityError):
            save_receipt(self.db, receipt=receipt(), **self.args)
        self.assertEqual(
            reopen_receipt(self.db, expected_anchor=anchor, **self.args)["trials"], 48
        )

    def test_changed_response_detected_after_reopen(self):
        anchor = save_receipt(self.db, receipt=receipt(), **self.args)
        with sqlite3.connect(self.db) as conn:
            row = conn.execute(
                "SELECT envelope FROM synthetic_teaching_receipts"
            ).fetchone()
            envelope = json.loads(row[0])
            envelope["receipt"]["rows"][0]["actual"] = "NORI"
            conn.execute(
                "UPDATE synthetic_teaching_receipts SET envelope=?",
                (json.dumps(envelope),),
            )
        with self.assertRaises(ValueError):
            reopen_receipt(self.db, expected_anchor=anchor, **self.args)

    def test_other_profile_cannot_reuse_anchor(self):
        anchor = save_receipt(self.db, receipt=receipt(), **self.args)
        other = self.args | {"profile": "lab-B"}
        save_receipt(self.db, receipt=receipt(), **other)
        with self.assertRaises(ValueError):
            reopen_receipt(self.db, expected_anchor=anchor, **other)

    def test_missing_db_not_created_on_read(self):
        with self.assertRaises(sqlite3.OperationalError):
            reopen_receipt(self.db, expected_anchor="a" * 64, **self.args)
        self.assertFalse(self.db.exists())

    def test_incomplete_receipt_never_stored(self):
        data = receipt()
        data["rows"].pop()
        with self.assertRaises(ValueError):
            save_receipt(self.db, receipt=data, **self.args)
        self.assertFalse(self.db.exists())
