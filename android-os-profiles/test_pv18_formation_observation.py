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
            result = op(a, "localDiagnostic", command="formation.observe")
            self.assertEqual(result["counts"], {"response_echo": 3})
            self.assertEqual(len(result["candidates"]), 1)
            self.assertFalse(result["activated"])
            self.assertFalse(result["central_authorized"])
            self.assertFalse(result["candidates"][0]["behavior_certified"])
            self.assertNotIn("PRIVATE QUESTION", json.dumps(result))
            other = op(b, "localDiagnostic", command="formation.observe")
            self.assertEqual(other["counts"], {"response_echo": 1})
            self.assertEqual(other["candidates"], [])
            op(a, "localDiagnostic", command="memory.clear")
            paused = op(a, "localDiagnostic", command="formation.observe")
            self.assertEqual(paused["status"], "PAUSED")
            self.assertEqual(paused["observed"], 0)
            with self.assertRaises(PermissionError):
                op("", "localDiagnostic", command="formation.observe")


if __name__ == "__main__":
    unittest.main()
