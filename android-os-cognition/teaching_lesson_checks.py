"""Recovery and withholding tests; no model generation."""

import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from teaching_lesson_candidate import recover_context, save_lesson
from teaching_receipt_candidate import IRRELEVANT, LESSON, digest, protocol


class LessonChecks(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "lessons.db"
        self.scope = {
            "profile": "lab-A",
            "candidate": "c1",
            "protocol_sha": digest(protocol()),
        }

    def save(self):
        return save_lesson(self.db, **self.scope, lesson=LESSON, irrelevant=IRRELEVANT)

    def test_recover_in_new_process(self):
        anchor = self.save()
        script = (
            "import sys,json; from pathlib import Path; "
            "from teaching_lesson_candidate import recover_context; "
            "print(json.dumps(recover_context(Path(sys.argv[1]), "
            "**json.loads(sys.argv[2]), "
            "expected_anchor=sys.argv[3], condition='lesson')))"
        )
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(self.db),
                json.dumps(self.scope),
                anchor,
            ],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        self.assertEqual(json.loads(result.stdout), LESSON)

    def test_baseline_withholds_lesson_without_read(self):
        self.assertEqual(
            recover_context(
                self.db, **self.scope, expected_anchor="", condition="baseline"
            ),
            "",
        )
        self.assertFalse(self.db.exists())

    def test_irrelevant_condition(self):
        anchor = self.save()
        self.assertEqual(
            recover_context(
                self.db, **self.scope, expected_anchor=anchor, condition="irrelevant"
            ),
            IRRELEVANT,
        )

    def test_duplicate_and_foreign_scope(self):
        anchor = self.save()
        with self.assertRaises(sqlite3.IntegrityError):
            self.save()
        with self.assertRaises(ValueError):
            recover_context(
                self.db,
                **(self.scope | {"profile": "lab-B"}),
                expected_anchor=anchor,
                condition="lesson",
            )

    def test_tamper_and_wrong_protocol(self):
        anchor = self.save()
        with self.assertRaises(ValueError):
            recover_context(
                self.db,
                **(self.scope | {"protocol_sha": "a" * 64}),
                expected_anchor=anchor,
                condition="lesson",
            )
        with sqlite3.connect(self.db) as conn:
            raw = conn.execute("SELECT envelope FROM synthetic_lessons").fetchone()[0]
            data = json.loads(raw)
            data["lesson"] = "modified"
            conn.execute("UPDATE synthetic_lessons SET envelope=?", (json.dumps(data),))
        with self.assertRaises(ValueError):
            recover_context(
                self.db, **self.scope, expected_anchor=anchor, condition="lesson"
            )

    def test_archive_contains_no_case_fields(self):
        self.save()
        with sqlite3.connect(self.db) as conn:
            raw = conn.execute("SELECT envelope FROM synthetic_lessons").fetchone()[0]
        self.assertEqual(
            set(json.loads(raw)),
            {"profile", "candidate", "protocol_sha", "lesson", "irrelevant"},
        )

    def test_unknown_condition_rejected(self):
        anchor = self.save()
        with self.assertRaises(ValueError):
            recover_context(
                self.db, **self.scope, expected_anchor=anchor, condition="unknown"
            )
