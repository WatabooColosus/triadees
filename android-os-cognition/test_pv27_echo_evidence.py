"""Synthetic education provenance and candidate-only experience integration."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from echo_evidence_bridge import archive_echo_observation
from echo_inference_lab import measure_echo_case
from triade.models.android_native_provider import MODEL_SHA, AndroidNativeProvider

from triade.core.neuron_registry import NeuronRegistry
from triade.db import connection_metrics, sqlite3
from triade.qualia.bus import QualiaBus


class EchoEvidenceTests(unittest.TestCase):
    def test_ordered_candidate_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "echo-evidence.sqlite3"
            baseline = connection_metrics()["open_connections"]
            registry = NeuronRegistry(db_path=db)
            labels = iter(["NO", "SI", "NO"])

            def transport(system, prompt, limit):
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": next(labels),
                        "generated_tokens": 2,
                        "prompt_tokens": 100,
                    }
                )

            provider = AndroidNativeProvider(transport)
            results = [
                measure_echo_case(provider, "echo-1", phase=phase)
                for phase in ("baseline", "assisted", "unassisted_repeat")
            ]
            with (
                patch("socket.socket.connect", side_effect=AssertionError("network")),
                patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
            ):
                first = archive_echo_observation(db, results[0])
                with self.assertRaises(ValueError):
                    archive_echo_observation(
                        db, results[2], parent_id=first["packet_id"]
                    )
                forged = dict(results[0], passed=True)
                with self.assertRaises(ValueError):
                    archive_echo_observation(db, forged)
                second = archive_echo_observation(
                    db, results[1], parent_id=first["packet_id"]
                )
                final = archive_echo_observation(
                    db, results[2], parent_id=second["packet_id"]
                )
            bus = QualiaBus(db_path=db, allow_learning=False)
            window = bus.continuity.restore_window(final["packet_id"], predecessors=2)
            self.assertEqual(
                [
                    json.loads(item.experience["observation"])["phase"]
                    for item in window
                ],
                ["unassisted_repeat", "assisted", "baseline"],
            )
            self.assertTrue(final["crystal"]["observation_anchors_matched"])
            self.assertFalse(final["crystal"]["learning_admitted"])
            self.assertFalse(final["central_review"]["execution_authorized"])
            self.assertFalse(final["promotion_allowed"])
            self.assertEqual(registry.list_neurons(), [])
            with sqlite3.connect(db) as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM semantic_documents"
                ).fetchone()[0]
                self.assertEqual(count, 0)
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_EDUCATION_BRIDGE_PASS packets=3 native=false learned=false")
