"""Central-led candidate formation and curriculum proposal in mobile package."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from triade.core.mobile_neuron_planning import plan_mobile_neuron
from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.db import sqlite3


class MobileNeuronPlanningTests(unittest.TestCase):
    def test_new_candidate_and_compatible_definition_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "neurons.sqlite3"
            registry = NeuronRegistry(db_path=db)
            with sqlite3.connect(db) as conn:
                before = conn.execute("SELECT * FROM semantic_documents").fetchall()
            with (
                patch("socket.socket.connect", side_effect=AssertionError("network")),
                patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
            ):
                missing = plan_mobile_neuron(
                    db, evidence_refs=[], reason="response_echo"
                )
                self.assertEqual(missing["status"], "blocked")
                result = plan_mobile_neuron(
                    db, evidence_refs=["fixture:echo"], reason="response_echo"
                )
                self.assertEqual(result["status"], "candidate_plan", result)
                self.assertIn("creator", result["central"]["route"]["steps"])
                candidate = result["candidate"]
                self.assertFalse(candidate["competence_certified"])
                self.assertFalse(candidate["activation_policy"]["auto_stable_allowed"])
                self.assertFalse(candidate["activation_policy"]["auto_approve"])
                self.assertEqual(candidate["activation"], "not_activated")
                self.assertFalse(result["curriculum"]["learned"])
                self.assertFalse(result["execution_authorized"])
                self.assertEqual(registry.list_neurons(), [])
                spec = NeuronCreator().create(
                    name="neurona-educadora-de-salida",
                    mission="Verificar repetición de respuesta.",
                    domain="output_governance",
                    triggers=["response_echo"],
                    inputs_allowed=["operational_metadata"],
                    outputs_allowed=["diagnostic_proposal"],
                    forbidden_actions=[
                        "bypass_safety",
                        "self_approve",
                        "write_stable_memory",
                    ],
                )
                spec.status = "candidate"
                registry.create_if_missing(spec)
                reused = plan_mobile_neuron(
                    db, evidence_refs=["fixture:echo"], reason="response_echo"
                )
                self.assertEqual(reused["status"], "candidate_plan", reused)
                self.assertIn("reuse_capability", reused["central"]["route"]["steps"])
                self.assertNotIn("candidate", reused)
                self.assertFalse(reused["learning_admitted"])
                self.assertEqual(len(registry.list_neurons()), 1)
                self.assertEqual(registry.get_neuron(spec.name)["status"], "candidate")
            with sqlite3.connect(db) as conn:
                self.assertEqual(
                    conn.execute("SELECT * FROM semantic_documents").fetchall(), before
                )
            print("PV27_NEURON_PLAN_PASS candidate=true reuse=true production=false")
