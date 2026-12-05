"""Host acceptance for isolated profiles; native transport is a fixture here."""

import json
import tempfile
import unittest

from local_profiles import dispatch
from triade.models.android_native_provider import MODEL_SHA


class Transport:
    def __init__(self):
        self.prompts = []

    def generate(self, system, prompt, limit):
        self.prompts.append(prompt)
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "cpu_threads": 2,
                "gpu_layers": 0,
                "context": 1024,
                "generated_tokens": 7,
                "prompt_tokens": 100,
                "response": "Respuesta de prueba " + str(len(self.prompts)),
            }
        )


class ProfileTests(unittest.TestCase):
    def test_account_and_history(self):
        with tempfile.TemporaryDirectory() as root:

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            transport = Transport()
            alice = op("", "localRegister", username="alice", password="passphrase-123")
            a = alice["token"]
            self.assertIn(
                "error",
                op("", "localLogin", username="alice", password="wrong-password"),
            )
            cid = op(a, "localNew")["id"]
            result = op(a, "localSend", id=cid, text="Analiza el cielo azul.")
            self.assertEqual(result["status"], "completed", result)
            result = op(a, "localSend", id=cid, text="Recuerdas el tema anterior?")
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(len(result["turns"]), 2)
            self.assertIn("Analiza el cielo azul.", transport.prompts[-1])
            op(a, "localLogout")
            with self.assertRaises(PermissionError):
                op(a, "localHistory", id=cid)
            b = op("", "localRegister", username="bob", password="passphrase-456")[
                "token"
            ]
            self.assertEqual(op(b, "localList")["conversations"], [])
            with self.assertRaises(PermissionError):
                op(b, "localHistory", id=cid)
            a2 = op("", "localLogin", username="alice", password="passphrase-123")[
                "token"
            ]
            self.assertNotEqual(a, a2)
            self.assertEqual(len(op(a2, "localHistory", id=cid)["turns"]), 2)
            self.assertEqual(op(a2, "localStatus")["sqlite"], "ok")

    def test_failed_generation_is_not_template(self):
        with tempfile.TemporaryDirectory() as root:

            def op(token, name, **values):
                return json.loads(dispatch(root, token, name, json.dumps(values), None))

            a = op("", "localRegister", username="alice", password="passphrase-123")[
                "token"
            ]
            cid = op(a, "localNew")["id"]
            result = op(a, "localSend", id=cid, text="Analiza el cielo azul.")
            self.assertEqual(result["status"], "blocked")
            self.assertIsNone(result["turns"][0]["answer"])


    def test_health_and_isolated_storage_lab(self):
        with tempfile.TemporaryDirectory() as root:
            auth = json.loads(
                dispatch(
                    root,
                    "",
                    "localRegister",
                    json.dumps(
                        {"username": "labuser", "password": "test-only-phrase-123"}
                    ),
                )
            )
            token = auth["token"]
            before = json.loads(dispatch(root, token, "localList", "{}"))
            result = json.loads(
                dispatch(
                    root, token, "localDiagnostic", '{"command":"lab.storage"}'
                )
            )
            self.assertEqual(result["status"], "PASS")
            self.assertTrue(result["reopen_recovery"])
            self.assertFalse(result["semantic_recall"])
            self.assertEqual(
                before, json.loads(dispatch(root, token, "localList", "{}"))
            )
            health = json.loads(dispatch(root, token, "localStatus", "{}"))
            self.assertEqual(health["sqlite"], "ok")
            self.assertTrue(health["foreign_keys_ok"])
            self.assertIsNone(health["last_native"])
            self.assertFalse(health["runner_connected"])
            self.assertFalse(health["semantic_recall"])
            self.assertEqual(health["turn_counts"], {})
            with self.assertRaises(PermissionError):
                dispatch(root, "", "localDiagnostic", '{"command":"lab.storage"}')


if __name__ == "__main__":
    unittest.main()
