"""Canonical Qualia bus observation with persistent continuity, no learning."""

import sys
import tempfile
import unittest
from pathlib import Path

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.db import connection_metrics, sqlite3
from triade.qualia.adapters import qualia_context_for_memory
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience


class CanonicalQualiaTests(unittest.TestCase):
    def test_observation_continuity_and_disabled_learning(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "qualia.sqlite3"
            baseline = connection_metrics()["open_connections"]
            bodega = Bodega(db_path=db)
            first = InputPacket("fixture one", source="synthetic_lab")
            second = InputPacket("fixture two", source="synthetic_lab")
            bodega.create_run(first)
            bodega.create_run(second)
            bus = QualiaBus(db_path=db, allow_learning=False)

            def experience(run):
                return NeuronExperience(
                    run_id=run.run_id,
                    mission="Verify fixture",
                    observation="Synthetic evidence",
                    proposed_learning="Unverified fixture claim",
                    confidence=0.6,
                    evidence_refs=["fixture:local"],
                )

            exp = experience(first)
            before = bus.store.counts()
            with self.assertRaises(PermissionError):
                bus.publish_experience(exp)
            with self.assertRaises(PermissionError):
                bus.publish_qualia_packet(exp)
            with self.assertRaises(PermissionError):
                bus.route_to_learning(exp)
            self.assertEqual(bus.store.counts(), before)
            packet = bus.publish_qualia_packet(exp, ingest_learning=False)
            reopened = QualiaBus(db_path=db, allow_learning=False)
            child = reopened.publish_qualia_packet(
                experience(second),
                parent_packet_id=packet.id,
                parent_run_id=first.run_id,
                ingest_learning=False,
            )
            self.assertEqual(child.continuity.chain_id, packet.continuity.chain_id)
            self.assertEqual(child.continuity.depth, 2)
            self.assertEqual(child.continuity.bridged_sessions, 1)
            context = qualia_context_for_memory(db, run_id=second.run_id)
            self.assertEqual(context["status"], "ok")
            self.assertEqual(
                context["central_knowledge_packets"][0]["status"], "hypothesis"
            )
            self.assertEqual(
                reopened.store.list_storage_packets(run_id=second.run_id)[0][
                    "promotion_status"
                ],
                "candidate",
            )
            self.assertNotIn("triade.learning.pipeline", sys.modules)
            with sqlite3.connect(db) as con:
                self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_QUALIA_PASS continuity=true learning=false production=false")
