"""Recover complete Qualia packets from a separate interpreter."""

import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.db import connection_metrics, sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience


class QualiaArchiveTests(unittest.TestCase):
    def test_pv56_parent_run_mismatch_with_valid_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "archive.sqlite3"
            bodega = Bodega(db_path=db)
            bus = QualiaBus(db_path=db, allow_learning=False, archive_packets=True)
            first = InputPacket("first", source="synthetic_lab")
            second = InputPacket("second", source="synthetic_lab")
            bodega.create_run(first)
            bodega.create_run(second)
            parent = bus.publish_qualia_packet(
                NeuronExperience(run_id=first.run_id, observation="first"),
                ingest_learning=False,
            )
            child = bus.publish_qualia_packet(
                NeuronExperience(run_id=second.run_id, observation="second"),
                parent_packet_id=parent.id,
                parent_run_id=first.run_id,
                ingest_learning=False,
            )
            payload = asdict(child)
            payload["continuity"]["parent_run_id"] = second.run_id
            encoded = json.dumps(
                payload, ensure_ascii=False, sort_keys=True, allow_nan=False
            )
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE experience_packet_archive "
                    "SET payload_json=?,payload_sha256=? WHERE packet_id=?",
                    (encoded, sha256(encoded.encode("utf-8")).hexdigest(), child.id),
                )
            reopened = QualiaBus(db_path=db, allow_learning=False, archive_packets=True)
            with self.assertRaisesRegex(ValueError, "ancestry integrity"):
                reopened.continuity.restore_packet(child.id)
            with self.assertRaisesRegex(ValueError, "ancestry integrity"):
                reopened.continuity.restore_window(child.id)
            self.assertEqual(reopened.continuity.restore_packet(parent.id), parent)

    def test_restart_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "archive.sqlite3"
            baseline = connection_metrics()["open_connections"]
            bodega = Bodega(db_path=db)
            bus = QualiaBus(db_path=db, allow_learning=False, archive_packets=True)
            packets = []
            for text in ("La prueba funciona.", "La prueba no funciona."):
                run = InputPacket("synthetic fixture", source="synthetic_lab")
                bodega.create_run(run)
                parent = packets[-1] if packets else None
                packets.append(
                    bus.publish_qualia_packet(
                        NeuronExperience(
                            run_id=run.run_id,
                            mission="Verify fixture",
                            observation=text,
                            confidence=0.712345,
                            evidence_refs=["fixture:local"],
                        ),
                        parent_packet_id=parent.id if parent else "",
                        parent_run_id=parent.run_id if parent else "",
                        ingest_learning=False,
                    )
                )
            code = (
                "import sys,json; from dataclasses import asdict; "
                "from triade.qualia.continuity import ContinuityEngine; "
                "from triade.core.crystal import Crystal; "
                "engine=ContinuityEngine(sys.argv[1]); "
                "window=engine.restore_window(sys.argv[2]); "
                "report=Crystal().compare_experience_chain("
                "window[0],window[1:],engine); "
                "print(json.dumps({'packets':[asdict(p) for p in window],"
                "'report':report}))"
            )
            raw = subprocess.check_output(
                [sys.executable, "-S", "-c", code, str(db), packets[-1].id],
                text=True,
                cwd=tmp,
                timeout=20,
            )
            recovered = json.loads(raw)
            self.assertEqual(
                recovered["packets"], [asdict(item) for item in reversed(packets)]
            )
            self.assertEqual(recovered["report"]["status"], "needs_review")
            self.assertFalse(recovered["report"]["full_packet_authenticated"])
            self.assertFalse(recovered["report"]["learning_admitted"])
            # A failure after anchor insertion must roll back that anchor.
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "CREATE TRIGGER reject_archive BEFORE INSERT "
                    "ON experience_packet_archive BEGIN "
                    "SELECT RAISE(ABORT, 'fixture rejection'); END"
                )
                count = conn.execute(
                    "SELECT COUNT(*) FROM experience_continuity"
                ).fetchone()[0]
            before = bus.store.counts()
            run = InputPacket("failure fixture", source="synthetic_lab")
            bodega.create_run(run)
            with self.assertRaises(sqlite3.IntegrityError):
                bus.publish_qualia_packet(
                    NeuronExperience(run_id=run.run_id, observation="failure"),
                    ingest_learning=False,
                )
            self.assertEqual(bus.store.counts(), before)
            with sqlite3.connect(db) as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT COUNT(*) FROM experience_continuity"
                    ).fetchone()[0],
                    count,
                )
                conn.execute(
                    "UPDATE experience_packet_archive SET payload_json='{}' "
                    "WHERE packet_id=?",
                    (packets[-1].id,),
                )
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            with self.assertRaisesRegex(ValueError, "integrity"):
                bus.continuity.restore_packet(packets[-1].id)
            with self.assertRaises(ValueError):
                bus.continuity.restore_window(packets[0].id, predecessors=17)
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_ARCHIVE_PASS restart=true atomic_anchor=true production=false")
            print("PV27_ATOMIC_OBSERVATION_PASS rollback=true production=false")
