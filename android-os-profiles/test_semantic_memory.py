"""Host fixtures exercise persistence, ownership, deletion and stale evidence."""

import json
import tempfile
import unittest
from contextlib import closing

from local_profiles import _connect, dispatch
from semantic_memory import MODEL_SHA


class Transport:
    def generate(self, system, prompt, limit):
        from triade.models.android_native_provider import MODEL_SHA as QWEN_SHA

        self.prompt = prompt
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": QWEN_SHA,
                "cpu_threads": 2,
                "gpu_layers": 0,
                "context": 1024,
                "generated_tokens": 7,
                "prompt_tokens": 100,
                "response": "Respuesta de fixture.",
            }
        )

    def nomicVector(self, role, text):
        vector = [0.0] * 768
        vector[0 if "bater" in text.lower() else 1] = 1.0
        return json.dumps(
            {"status": "PASS", "model_sha256": MODEL_SHA, "vector": vector}
        )


class SemanticMemoryTests(unittest.TestCase):
    def test_explicit_index_search_and_isolation(self):
        with tempfile.TemporaryDirectory() as root:
            transport = Transport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            a = op("", "localRegister", username="alice", password="passphrase-123")[
                "token"
            ]
            cid = op(a, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                for ident, text, status in [
                    ("a", "Mi batería se descarga", "completed"),
                    ("b", "Me gustan las plantas", "completed"),
                    ("c", "No indexar pendiente", "pending"),
                ]:
                    con.execute(
                        "INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,?)",
                        (ident, cid, text, status),
                    )
            self.assertEqual(op(a, "localStatus")["semantic_index_count"], 0)
            self.assertEqual(
                op(a, "localDiagnostic", command="memory.index", id=cid)["added"], 2
            )
            self.assertEqual(
                op(a, "localDiagnostic", command="memory.index", id=cid)["added"], 0
            )
            hits = op(a, "localDiagnostic", command="memory.search", text="batería")[
                "hits"
            ]
            self.assertEqual(hits[0]["turn"], "a")
            other = op(a, "localNew")["id"]
            without = op(a, "localSend", id=other, text="batería")
            self.assertEqual(without["last"]["recall"]["state"], "not_requested")
            self.assertNotIn("Mi batería se descarga", transport.prompt)
            with_memory = op(
                a, "localSend", id=other, text="batería de nuevo", use_memory=True
            )
            self.assertEqual(with_memory["last"]["recall"]["state"], "included")
            self.assertEqual(with_memory["last"]["recall"]["sources"][0]["turn"], "a")
            self.assertIn("Mi batería se descarga", transport.prompt)
            op(a, "localLogout")
            b = op("", "localRegister", username="bob", password="passphrase-456")[
                "token"
            ]
            self.assertEqual(
                op(b, "localDiagnostic", command="memory.search", text="batería")[
                    "hits"
                ],
                [],
            )
            with self.assertRaises(PermissionError):
                op(b, "localDiagnostic", command="memory.index", id=cid)
            a = op("", "localLogin", username="alice", password="passphrase-123")[
                "token"
            ]
            self.assertEqual(op(a, "localStatus")["semantic_index_count"], 2)
            self.assertEqual(
                op(a, "localDiagnostic", command="memory.clear")["deleted"], 2
            )
            self.assertEqual(len(op(a, "localHistory", id=cid)["turns"]), 3)
            with self.assertRaises(PermissionError):
                op("", "localDiagnostic", command="memory.clear")
