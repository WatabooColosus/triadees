"""Portable preflight and artifact evidence, without external dispatch."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from triade.core.contracts import InputPacket, MemoryPacket, SafetyPacket
from triade.core.output_gate import sanitize_user_response
from triade.core.response_governance import ResponseCoherenceGate
from triade.core.run_artifacts import write_run_artifacts, write_run_integrity
from triade.core.runner_preflight import enrich_research, prepare_input


class PortablePreflightTests(unittest.TestCase):
    def test_local_only_does_not_dispatch_and_preserves_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packet = InputPacket("Busca en internet", source="synthetic_lab")
            memory = MemoryPacket(run_id=packet.run_id)
            with (
                patch("socket.socket.connect", side_effect=AssertionError("network")),
                patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
                patch(
                    "triade.core.runner_preflight.record_internal_error",
                    side_effect=AssertionError("unexpected dependency"),
                ),
            ):
                prepare_input(
                    packet,
                    packet.user_input,
                    packet.source,
                    root / "memory.sqlite3",
                    root / "runs",
                    local_only=True,
                )
                enrich_research(
                    packet,
                    memory,
                    packet.user_input,
                    packet.source,
                    root / "memory.sqlite3",
                    local_only=True,
                )
            self.assertFalse(packet.context["preflight_policy"]["web_research"])
            self.assertFalse(packet.context["preflight_policy"]["goal_dispatch"])
            self.assertFalse(packet.context["research_policy"]["autonomous_research"])
            self.assertFalse((root / "memory.sqlite3").exists())
            safety = SafetyPacket(packet.run_id, "blocked", "high")
            response = ResponseCoherenceGate().apply(
                user_input=packet.user_input,
                intent="conversation",
                risk="high",
                crystal_temporal_status=None,
                safety=safety,
                memory_recall={},
                neuron_contribution_summary=None,
                qualia_hypothesis=None,
                output_preliminary="Ejecutado correctamente.",
            )
            self.assertIn("bloqueada", response.response_final)
            self.assertNotIn("Ejecutado correctamente", response.response_final)
            cleaned = sanitize_user_response("context summary", "Hola", "conversation")
            self.assertTrue(cleaned["modified"])
            run_path = root / "runs" / packet.run_id
            names = write_run_artifacts(
                run_path,
                {"input.json": packet.to_dict(), "safety.json": safety.to_dict()},
            )
            self.assertEqual(names, ["input.json", "safety.json"])
            self.assertFalse((run_path / "CLOSED").exists())
            write_run_integrity(run_path=run_path, integrity={"synthetic": True})
            self.assertEqual(
                json.loads((run_path / "safety.json").read_text())["status"], "blocked"
            )
            self.assertEqual((run_path / "CLOSED").read_text(), "closed\n")
            print("PV27_PREFLIGHT_PASS local=true runner=false production=false")
