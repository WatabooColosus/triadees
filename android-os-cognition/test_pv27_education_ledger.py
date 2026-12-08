"""Prospective lab sessions survive reopening and reject invalid transitions."""

import tempfile
import unittest
from pathlib import Path

from echo_education_ledger import EchoEducationLedger
from mobile_cycle import is_response_echo

from triade.db import connection_metrics, sqlite3


class EducationLedgerTests(unittest.TestCase):
    def test_ordered_persistence_and_regressions(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "education-lab.sqlite3"
            baseline = connection_metrics()["open_connections"]
            ledger = EchoEducationLedger(db)
            ident = ledger.start(is_response_echo)
            with self.assertRaises(ValueError):
                ledger.measure(ident, is_response_echo)
            self.assertEqual(ledger.read(ident)["phase"], "baseline")
            reopened = EchoEducationLedger(db)
            prepared = reopened.prepare(ident)
            self.assertEqual(prepared["baseline"]["correct"], 8)
            self.assertFalse(prepared["curriculum"]["learned"])
            with self.assertRaises(ValueError):
                reopened.prepare(ident)
            result = EchoEducationLedger(db).measure(ident, is_response_echo)
            self.assertEqual(result["phase"], "measured")
            self.assertEqual(result["comparison"]["delta"], 0)
            self.assertFalse(result["learning_demonstrated"])
            self.assertFalse(result["promotion_allowed"])
            with self.assertRaises(ValueError):
                reopened.measure(ident, is_response_echo)
            self.assertEqual(reopened.read(ident), result)

            def always_echo(question, answer):
                return True

            other = ledger.start(is_response_echo)
            ledger.prepare(other)
            failed = ledger.measure(other, always_echo)
            self.assertEqual(failed["comparison"]["regressions"], 4)
            self.assertFalse(failed["comparison"]["rubric_passed"])
            self.assertFalse(failed["execution_authorized"])
            self.assertEqual(ledger.read(ident), result)
            with sqlite3.connect(db) as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM echo_lab_sessions").fetchone()[
                        0
                    ],
                    2,
                )
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print(
                "PV27_EDUCATION_LEDGER_PASS sessions=2 learned=false production=false"
            )
