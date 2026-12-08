"""Exercise original Bodega with isolated synthetic memory in the mobile package."""

import tempfile
import unittest
from pathlib import Path

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.db import connection_metrics, sqlite3


class CanonicalBodegaTests(unittest.TestCase):
    def test_reopened_memory_is_governed_and_profile_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "profile-a.sqlite3"
            other = root / "profile-b.sqlite3"
            baseline = connection_metrics()["open_connections"]
            bodega = Bodega(db_path=db)
            packet = InputPacket("pvfixture", source="synthetic_lab")
            bodega.create_run(packet)
            with sqlite3.connect(db) as con:
                for state in ("stable", "experimental", "candidate", "rejected"):
                    con.execute(
                        "INSERT INTO semantic_documents "
                        "(document_id,content,normalized_content,content_hash,"
                        "domain,source_ref,status) VALUES (?,?,?,?,?,?,?)",
                        (
                            state,
                            "pvfixture " + state,
                            "pvfixture " + state,
                            "fixture-" + state,
                            "synthetic",
                            "fixture:" + state,
                            state,
                        ),
                    )
            reopened = Bodega(db_path=db)
            result = reopened.recall(packet)
            self.assertEqual(result.run_id, packet.run_id)
            self.assertEqual(
                {item["document_id"] for item in result.semantic_matches}, {"stable"}
            )
            explicit = reopened.recall(packet, semantic_allow_experimental=True)
            self.assertEqual(
                {item["document_id"] for item in explicit.semantic_matches},
                {"stable", "experimental"},
            )
            isolated = Bodega(db_path=other).recall(packet)
            self.assertEqual(isolated.semantic_matches, [])
            with sqlite3.connect(db) as con:
                row = con.execute(
                    "SELECT status FROM runs WHERE run_id=?", (packet.run_id,)
                ).fetchone()
                self.assertEqual(row[0], "created")
                self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_BODEGA_PASS synthetic=true runner=false production=false")
