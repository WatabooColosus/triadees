"""Mobile resource regression for canonical SQLite connection lifecycle."""

import tempfile
import unittest
from pathlib import Path

from metabolic_continuity import tick
from test_pv26_resident_maintenance import Sensors

from triade.db import connection_metrics, sqlite3
from triade.metabolism.needs import NeedsQueue


class ResourceHygieneTests(unittest.TestCase):
    def test_needs_queue_closes_and_commits_each_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cycle = tick(root, Sensors())
            self.assertEqual(cycle["status"], "PASS")
            db = root / "metabolic.sqlite3"
            queue = NeedsQueue(db)
            baseline = connection_metrics()
            for _ in range(32):
                need = queue._create_need("health_check", {"fixture": True})
                queue.persist_need(need, cycle["cycle_id"])
                rows = queue.pending(limit=1000)
                self.assertIn(need.need_id, {row["need_id"] for row in rows})
                self.assertEqual(
                    connection_metrics()["open_connections"],
                    baseline["open_connections"],
                )
            final = connection_metrics()
            self.assertEqual(final["opened_total"] - baseline["opened_total"], 64)
            self.assertEqual(final["closed_total"] - baseline["closed_total"], 64)
            with sqlite3.connect(db) as con:
                self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0], "ok")
