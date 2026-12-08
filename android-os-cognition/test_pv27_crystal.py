"""Compare canonical Qualia ancestry without promoting experience to knowledge."""

import copy
import tempfile
import unittest
from pathlib import Path

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.crystal import Crystal
from triade.db import connection_metrics, sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience


class MobileCrystalTests(unittest.TestCase):
    def test_comparison_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "experience.sqlite3"
            baseline = connection_metrics()["open_connections"]
            bodega = Bodega(db_path=db)
            bus = QualiaBus(db_path=db, allow_learning=False)

            def observe(text, parent=None):
                run = InputPacket("synthetic mission", source="synthetic_lab")
                bodega.create_run(run)
                return bus.publish_qualia_packet(
                    NeuronExperience(
                        run_id=run.run_id,
                        mission="Verify fixture",
                        observation=text,
                        confidence=0.7,
                        evidence_refs=["fixture:local"],
                    ),
                    parent_packet_id=parent.id if parent else "",
                    parent_run_id=parent.run_id if parent else "",
                    ingest_learning=False,
                )

            first = observe("La prueba funciona.")
            second = observe("La prueba funciona correctamente.", first)
            third = observe("La prueba no funciona.", second)
            reopened = QualiaBus(db_path=db, allow_learning=False)
            crystal = Crystal()
            consistent = crystal.compare_experience_chain(
                second, [first], reopened.continuity
            )
            self.assertEqual(consistent["status"], "candidate_comparison")
            conflict = crystal.compare_experience_chain(
                third, [second, first], reopened.continuity
            )
            self.assertEqual(conflict["status"], "needs_review")
            self.assertGreater(conflict["contradiction_indications"], 0)
            self.assertTrue(conflict["observation_anchors_matched"])
            for key in (
                "full_packet_authenticated",
                "independent_verification_completed",
                "stable_memory_written",
                "identity_updated",
                "learning_admitted",
            ):
                self.assertFalse(conflict[key], key)
            tampered = copy.deepcopy(third)
            tampered.experience["observation"] = "altered"
            with self.assertRaises(ValueError):
                crystal.compare_experience_chain(
                    tampered, [second, first], reopened.continuity
                )
            with self.assertRaises(ValueError):
                crystal.compare_experience_chain(third, [first], reopened.continuity)
            with self.assertRaises(ValueError):
                crystal.compare_experience_chain(third, [third], reopened.continuity)
            foreign = QualiaBus(
                db_path=Path(tmp) / "foreign.sqlite3", allow_learning=False
            )
            with self.assertRaises(ValueError):
                crystal.compare_experience_chain(third, [second], foreign.continuity)
            before = bus.store.counts()
            with self.assertRaises(ValueError):
                bus.publish_qualia_packet(
                    NeuronExperience(run_id=third.run_id, observation="invalid"),
                    parent_packet_id="missing-parent",
                    ingest_learning=False,
                )
            self.assertEqual(bus.store.counts(), before)
            with sqlite3.connect(db) as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM semantic_documents").fetchone()[
                        0
                    ],
                    0,
                )
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_CRYSTAL_PASS ancestry=true contradiction=true production=false")
