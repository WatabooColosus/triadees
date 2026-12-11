"""Host fixtures exercise persistence, ownership, deletion and stale evidence."""

import json
import tempfile
import unittest
from contextlib import closing

from local_profiles import _connect, dispatch
from semantic_memory import MODEL_SHA, exact_phrase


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
    def test_exact_phrase_boundaries(self):
        self.assertTrue(exact_phrase("Álvaro", "Me llamo Alvaro, mucho gusto"))
        self.assertFalse(exact_phrase("varo", "Me llamo Alvaro"))
        self.assertFalse(exact_phrase("de", "Me llamo Alvaro de Bogotá"))
        self.assertFalse(exact_phrase("Alvaro Bogotá", "Alvaro vive en Bogotá"))

    def test_low_cosine_exact_phrase_recall(self):
        class LowCosineTransport(Transport):
            def nomicVector(self, role, text):
                vector = [0.0] * 768
                if role == "query":
                    vector[0] = 1.0
                elif "Alvaro" in text:
                    vector[0] = 0.442
                    vector[1] = (1 - 0.442**2) ** 0.5
                else:
                    vector[0] = 0.55
                    vector[2] = (1 - 0.55**2) ** 0.5
                return json.dumps(
                    {"status": "PASS", "model_sha256": MODEL_SHA, "vector": vector}
                )

        with tempfile.TemporaryDirectory() as root:
            transport = LowCosineTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="fixture", password="test-only-pass"
            )["token"]
            source = op(token, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                for ident, text in [
                    ("name", "Me llamo Alvaro mucho gusto"),
                    ("other", "Me gustan las plantas"),
                ]:
                    con.execute(
                        "INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",
                        (ident, source, text),
                    )
            op(token, "localDiagnostic", command="memory.index", id=source)
            hits = op(token, "localDiagnostic", command="memory.search", text="Alvaro")[
                "hits"
            ]
            self.assertEqual(hits[0]["turn"], "name")
            self.assertTrue(hits[0]["exact_phrase"])
            self.assertAlmostEqual(hits[0]["score"], 0.442, places=3)
            destination = op(token, "localNew")["id"]
            result = op(
                token, "localSend", id=destination, text="Alvaro", use_memory=True
            )
            self.assertEqual(result["last"]["recall"]["state"], "included")
            self.assertIn("Me llamo Alvaro", transport.prompt)
            unrelated = op(
                token, "localSend", id=destination, text="Zoología", use_memory=True
            )
            self.assertEqual(unrelated["last"]["recall"]["state"], "no_candidate")

    def test_current_chat_name_without_embedding(self):
        with tempfile.TemporaryDirectory() as root:
            transport = Transport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="localname", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) "
                    "VALUES (?,?,?,'completed')",
                    ("name", cid, "Yome llamo Santiago mucho gusto"),
                )
            answer = op(token, "localSend", id=cid, text="Dime cómo me llamo")
            self.assertEqual(answer["last"]["recall"]["state"], "source_answered")
            self.assertEqual(
                answer["turns"][-1]["answer"], "Me dijiste que te llamas Santiago."
            )
            self.assertFalse(hasattr(transport, "prompt"))
            other = op(token, "localNew")["id"]
            answer = op(token, "localSend", id=other, text="Dime cómo me llamo")
            self.assertEqual(answer["last"]["recall"]["state"], "no_candidate")

    def test_name_recall_without_model_or_false_claim(self):
        with tempfile.TemporaryDirectory() as root:
            transport = Transport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="names", password="test-only-pass"
            )["token"]
            source = op(token, "localNew")["id"]
            destination = op(token, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",
                    ("name", source, "Me llamo Valeria mucho gusto"),
                )
            query = "Cómo te dije que me llamo"
            before = op(token, "localSend", id=destination, text=query, use_memory=True)
            self.assertEqual(before["last"]["recall"]["state"], "no_candidate")
            self.assertIn("No puedo confirmar", before["turns"][-1]["answer"])
            op(token, "localDiagnostic", command="memory.index", id=source)
            disabled = op(
                token, "localSend", id=destination, text=query, use_memory=False
            )
            self.assertEqual(disabled["last"]["recall"]["state"], "not_requested")
            result = op(token, "localSend", id=destination, text=query)
            self.assertEqual(result["last"]["recall"]["state"], "source_answered")
            self.assertEqual(result["last"]["recall"]["sources"][0]["turn"], "name")
            self.assertEqual(
                result["turns"][-1]["answer"], "Me dijiste que te llamas Valeria."
            )
            for variant in (
                "Recuerdas como me llamo?",
                "Yo te dije mi nombre recuérdalo",
            ):
                result = op(token, "localSend", id=destination, text=variant)
                self.assertEqual(result["last"]["recall"]["state"], "source_answered")
                self.assertEqual(
                    result["turns"][-1]["answer"], "Me dijiste que te llamas Valeria."
                )
            self.assertFalse(hasattr(transport, "prompt"))
            with closing(_connect(root)) as con, con:
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",
                    ("other_name", source, "Mi nombre es Mariana"),
                )
            op(token, "localDiagnostic", command="memory.index", id=source)
            conflict = op(
                token, "localSend", id=destination, text=query, use_memory=True
            )
            self.assertEqual(conflict["last"]["recall"]["state"], "ambiguous")
            self.assertEqual(conflict["last"]["recall"]["sources"], [])
            op(token, "localDiagnostic", command="memory.clear")
            cleared = op(
                token, "localSend", id=destination, text=query, use_memory=True
            )
            self.assertEqual(cleared["last"]["recall"]["state"], "no_candidate")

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
            observation = op(a, "localStatus")["semantic_search_observation"]
            self.assertEqual(observation["index_count"], 2)
            self.assertEqual(observation["returned"], 2)
            self.assertNotIn("query", observation)
            other = op(a, "localNew")["id"]
            without = op(a, "localSend", id=other, text="batería", use_memory=False)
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
            self.assertEqual(
                op(b, "localStatus")["semantic_search_observation"]["returned"], 0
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
            self.assertIsNone(op(a, "localStatus")["semantic_search_observation"])
            self.assertEqual(len(op(a, "localHistory", id=cid)["turns"]), 3)
            with self.assertRaises(PermissionError):
                op("", "localDiagnostic", command="memory.clear")

    def test_auto_index_backlog_privacy_pause_and_recovery(self):
        class AutoTransport(Transport):
            def metabolicSensors(self):
                return json.dumps({"ram_available_mb": 4096, "thermal": 0})

        with tempfile.TemporaryDirectory() as root:
            transport = AutoTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="automatic", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            op(token, "localSend", id=cid, text="Me llamo Valeria")
            op(token, "localSend", id=cid, text="Privado", use_memory=False)
            state = op(token, "localStatus")["memory_auto"]
            self.assertEqual(state["pending"], 1)
            self.assertEqual(
                op(token, "localDiagnostic", command="memory.auto")["added"], 1
            )
            self.assertEqual(
                op(token, "localDiagnostic", command="memory.auto")["added"], 0
            )
            self.assertEqual(
                op(token, "localDiagnostic", command="memory.index", id=cid)["added"],
                0,
            )
            op(token, "localDiagnostic", command="memory.clear")
            self.assertEqual(
                op(token, "localDiagnostic", command="memory.auto")["status"], "PAUSED"
            )
            op(token, "localLogout")
            token = op(
                "", "localLogin", username="automatic", password="test-only-pass"
            )["token"]
            self.assertFalse(op(token, "localStatus")["memory_auto"]["enabled"])
            op(token, "localDiagnostic", command="memory.auto.resume")
            self.assertEqual(
                op(token, "localDiagnostic", command="memory.auto")["added"], 1
            )
            hits = op(
                token, "localDiagnostic", command="memory.search", text="Valeria"
            )["hits"]
            self.assertEqual([h["question"] for h in hits], ["Me llamo Valeria"])

    def test_auto_queue_defers_oversize_without_starving_short_turns(self):
        class AutoTransport(Transport):
            def metabolicSensors(self):
                return json.dumps({"ram_available_mb": 4096, "thermal": 0})

        with tempfile.TemporaryDirectory() as root:
            transport = AutoTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="queue", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                con.executemany(
                    "INSERT INTO turns(id,conversation,question,status) "
                    "VALUES (?,?,?,'completed')",
                    [
                        ("long", cid, "á" * 257),
                        ("short", cid, "batería del dispositivo"),
                    ],
                )
            state = op(token, "localStatus")["memory_auto"]
            self.assertEqual(state["pending"], 2)
            self.assertEqual(state["deferred"], 1)
            self.assertEqual(state["indexable_pending"], 1)
            step = op(token, "localDiagnostic", command="memory.auto")
            self.assertEqual(step["added"], 1)
            self.assertEqual(step["pending"], 1)
            self.assertEqual(step["deferred"], 1)
            step = op(token, "localDiagnostic", command="memory.auto")
            self.assertEqual(step["status"], "BLOCKED")
            self.assertEqual(step["reason"], "deferred_input_requires_segmentation")
            self.assertEqual(
                op(token, "localDiagnostic", command="memory.index", id=cid)["added"],
                0,
            )
            self.assertEqual(len(op(token, "localHistory", id=cid)["turns"]), 2)
            with closing(_connect(root)) as con:
                self.assertEqual(
                    [row[0] for row in con.execute("SELECT turn FROM semantic_turns")],
                    ["short"],
                )

    def test_resident_permit_revoked_during_embedding(self):
        from semantic_memory import resident_step_json

        class Permit:
            active = True

            def allowed(self):
                return self.active

        class AutoTransport(Transport):
            def metabolicSensors(self):
                return json.dumps({"ram_available_mb": 4096, "thermal": 0})

            def nomicVector(self, role, text):
                permit.active = False
                return super().nomicVector(role, text)

        with tempfile.TemporaryDirectory() as root:
            permit = Permit()
            transport = AutoTransport()
            token = json.loads(
                dispatch(
                    root,
                    "",
                    "localRegister",
                    json.dumps({"username": "resident", "password": "test-only-pass"}),
                    transport,
                )
            )["token"]
            cid = json.loads(dispatch(root, token, "localNew", "{}", transport))["id"]
            with closing(_connect(root)) as con, con:
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) "
                    "VALUES (?,?,?,'completed')",
                    ("pending", cid, "batería"),
                )
            result = json.loads(resident_step_json(root, token, transport, permit))
            self.assertEqual(result["status"], "PAUSED")
            with closing(_connect(root)) as con:
                self.assertEqual(
                    con.execute("SELECT count(*) FROM semantic_turns").fetchone()[0],
                    0,
                )
            self.assertEqual(
                json.loads(resident_step_json(root, token, transport, permit))[
                    "status"
                ],
                "PAUSED",
            )

    def test_pv55_post_embedding_pressure_defers_without_losing_source(self):
        from semantic_memory import resident_step_json

        class Permit:
            def allowed(self):
                return True

        class AutoTransport(Transport):
            ram = 4096
            fail_after_embedding = True

            def metabolicSensors(self):
                return json.dumps({"ram_available_mb": self.ram, "thermal": 0})

            def nomicVector(self, role, text):
                if self.fail_after_embedding:
                    self.ram = 1000
                return super().nomicVector(role, text)

        with tempfile.TemporaryDirectory() as root:
            transport = AutoTransport()
            token = json.loads(
                dispatch(
                    root,
                    "",
                    "localRegister",
                    json.dumps({"username": "pressure", "password": "test-only-pass"}),
                    transport,
                )
            )["token"]
            cid = json.loads(dispatch(root, token, "localNew", "{}", transport))["id"]
            with closing(_connect(root)) as con, con:
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) "
                    "VALUES (?,?,?,'completed')",
                    ("pending", cid, "batería"),
                )
            permit = Permit()
            result = json.loads(resident_step_json(root, token, transport, permit))
            self.assertEqual(result["status"], "PAUSED")
            self.assertEqual(result["reason"], "post_embed_resource_limits")
            with closing(_connect(root)) as con:
                self.assertEqual(
                    con.execute("SELECT count(*) FROM semantic_turns").fetchone()[0],
                    0,
                )
                self.assertEqual(
                    con.execute(
                        "SELECT status FROM turns WHERE id='pending'"
                    ).fetchone()[0],
                    "completed",
                )
            transport.ram = 4096
            transport.fail_after_embedding = False
            result = json.loads(resident_step_json(root, token, transport, permit))
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["added"], 1)
            result = json.loads(resident_step_json(root, token, transport, permit))
            self.assertEqual(result["added"], 0)

    def test_pv64_cross_chat_recall_survives_local_top_five(self):
        with tempfile.TemporaryDirectory() as root:
            transport = Transport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="crosschat", password="test-only-pass"
            )["token"]
            source = op(token, "localNew")["id"]
            active = op(token, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                for i in range(6):
                    con.execute(
                        "INSERT INTO turns(id,conversation,question,status) "
                        "VALUES (?,?,?,'completed')",
                        (f"a-{i}", active, "Consulta batería"),
                    )
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) "
                    "VALUES (?,?,?,'completed')",
                    ("z-source", source, "Mi batería es electrónica"),
                )
            for cid in (source, active):
                op(token, "localDiagnostic", command="memory.index", id=cid)
            diagnostic = op(
                token, "localDiagnostic", command="memory.search", text="batería"
            )
            self.assertEqual(len(diagnostic["hits"]), 5)
            self.assertTrue(
                all(hit["conversation"] == active for hit in diagnostic["hits"])
            )
            result = op(token, "localSend", id=active, text="batería", use_memory=True)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["last"]["recall"]["state"], "included")
            self.assertEqual(result["last"]["recall"]["sources"][0]["turn"], "z-source")
            self.assertIn("Mi batería es electrónica", transport.prompt)

    def test_retrieval_beyond_legacy_capacity(self):
        import struct

        from semantic_memory import CAP, digest, search

        self.assertGreater(CAP, 512)
        with tempfile.TemporaryDirectory() as root:
            transport = Transport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="scale", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            other = op(
                "", "localRegister", username="other-scale", password="test-only-pass"
            )["token"]
            other_cid = op(other, "localNew")["id"]
            with closing(_connect(root)) as con, con:
                owner = con.execute(
                    "SELECT owner FROM conversations WHERE id=?", (cid,)
                ).fetchone()[0]
                other_owner = con.execute(
                    "SELECT owner FROM conversations WHERE id=?", (other_cid,)
                ).fetchone()[0]
                vector = struct.pack("<768f", 1.0, *([0.0] * 767))
                for n in range(520):
                    ident = f"scale-{n:04d}"
                    question = "Faro singular" if n == 519 else "batería"
                    con.execute(
                        "INSERT INTO turns(id,conversation,question,status) "
                        "VALUES (?,?,?,'completed')",
                        (ident, cid, question),
                    )
                    con.execute(
                        "INSERT INTO semantic_turns VALUES (?,?,?,?,?)",
                        (owner, ident, MODEL_SHA, digest(question), vector),
                    )
                con.execute(
                    "INSERT INTO turns(id,conversation,question,status) "
                    "VALUES (?,?,?,'completed')",
                    ("other-secret", other_cid, "Faro singular"),
                )
                con.execute(
                    "INSERT INTO semantic_turns VALUES (?,?,?,?,?)",
                    (
                        other_owner,
                        "other-secret",
                        MODEL_SHA,
                        digest("Faro singular"),
                        vector,
                    ),
                )
                result = search(con, owner, "Faro singular", transport)
                self.assertEqual(len(result["hits"]), 5)
                self.assertEqual(result["hits"][0]["turn"], "scale-0519")
                self.assertTrue(result["hits"][0]["exact_phrase"])
                self.assertNotIn(
                    "other-secret", [hit["turn"] for hit in result["hits"]]
                )
                con.execute("INSERT INTO memory_excluded VALUES (?)", ("scale-0519",))
                result = search(con, owner, "Faro singular", transport)
                self.assertNotIn("scale-0519", [hit["turn"] for hit in result["hits"]])
