"""Authenticated diagnostic tests using synthetic operational receipts."""

import json
import tempfile
import unittest
from contextlib import closing

from local_profiles import _connect, dispatch


class FormationObservationTests(unittest.TestCase):
    def test_scope_threshold_and_privacy(self):
        with tempfile.TemporaryDirectory() as root:

            def op(token, name, **values):
                return json.loads(dispatch(root, token, name, json.dumps(values)))

            a = op(
                "", "localRegister", username="formationa", password="test-only-pass"
            )["token"]
            ca = op(a, "localNew")["id"]
            b = op(
                "", "localRegister", username="formationb", password="test-only-pass"
            )["token"]
            cb = op(b, "localNew")["id"]
            evidence = json.dumps(
                {
                    "scope": "mobile_cognitive_slice",
                    "reason": "response_echo",
                }
            )
            with closing(_connect(root)) as con, con:
                for i, cid in enumerate((ca, ca, ca, ca, cb)):
                    con.execute(
                        "INSERT INTO turns(id,conversation,question,status,evidence) "
                        "VALUES (?,?,?,'blocked',?)",
                        (str(i), cid, "PRIVATE QUESTION", evidence),
                    )
                con.execute("INSERT INTO memory_excluded VALUES ('3')")
            with self.assertRaises(PermissionError):
                op(a, "localDiagnostic", command="formation.observe")
            a = op("", "localLogin", username="formationa", password="test-only-pass")[
                "token"
            ]
            result = op(a, "localDiagnostic", command="formation.observe")
            self.assertEqual(result["counts"], {"response_echo": 3})
            self.assertEqual(len(result["candidates"]), 1)
            self.assertFalse(result["activated"])
            self.assertFalse(result["central_authorized"])
            self.assertFalse(result["candidates"][0]["behavior_certified"])
            candidate = result["candidates"][0]
            decision = candidate["central_plan"]
            self.assertTrue(decision["proposal_allowed"])
            self.assertFalse(decision["execution_authorized"])
            self.assertFalse(decision["capability_reuse_checked"])
            self.assertEqual(
                decision["capability_lookup"]["status"], "registry_unavailable"
            )
            self.assertFalse(decision["creation_permitted"])
            self.assertFalse(candidate["educator_executed"])
            curriculum = candidate["education_curriculum"]
            self.assertEqual(curriculum["status"], "curriculum_proposal")
            self.assertEqual(len(curriculum["held_out_case_ids"]), 8)
            self.assertFalse(curriculum["learned"])
            self.assertFalse(curriculum["lesson_prepared"])
            modulation = decision["hypothalamus_modulation"]
            feedback = decision["hypothalamus_feedback"]
            self.assertEqual(modulation["signal"]["confidence"], 0.0)
            self.assertGreater(modulation["signal"]["curiosity"], 0.0)
            self.assertFalse(modulation["state_written"])
            self.assertEqual(feedback["action"], "request_registry_evidence")
            self.assertFalse(feedback["learning_admitted"])
            self.assertEqual(len(set(decision["route"]["evidence_refs"])), 3)
            self.assertEqual(
                decision["route"]["steps"][:3], ["hypothalamus", "central", "creator"]
            )
            self.assertIn("educator", decision["route"]["steps"])
            self.assertEqual(decision["safety"]["status"], "approved")
            self.assertNotIn("PRIVATE QUESTION", json.dumps(result))
            qualia = op(a, "localDiagnostic", command="qualia.observe")
            self.assertEqual(qualia["status"], "PASS")
            observation = qualia["observations"][0]
            self.assertEqual(observation["classification"], "recurrent")
            self.assertEqual(observation["occurrences"], 3)
            self.assertEqual(observation["central_status"], "hypothesis")
            self.assertFalse(qualia["learning_admitted"])
            self.assertFalse(qualia["stable_memory_written"])
            self.assertNotIn("PRIVATE QUESTION", json.dumps(qualia))
            b = op("", "localLogin", username="formationb", password="test-only-pass")[
                "token"
            ]
            other = op(b, "localDiagnostic", command="formation.observe")
            self.assertEqual(other["counts"], {"response_echo": 1})
            self.assertEqual(other["candidates"], [])
            other_qualia = op(b, "localDiagnostic", command="qualia.observe")
            self.assertEqual(
                other_qualia["observations"][0]["classification"], "isolated"
            )
            a = op("", "localLogin", username="formationa", password="test-only-pass")[
                "token"
            ]
            op(a, "localDiagnostic", command="memory.clear")
            paused = op(a, "localDiagnostic", command="formation.observe")
            self.assertEqual(paused["status"], "PAUSED")
            self.assertEqual(paused["observed"], 0)
            self.assertEqual(
                op(a, "localDiagnostic", command="qualia.observe")["status"], "PAUSED"
            )
            with self.assertRaises(PermissionError):
                op("", "localDiagnostic", command="formation.observe")


if __name__ == "__main__":
    unittest.main()
