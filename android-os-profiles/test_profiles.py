"""Host acceptance for isolated profiles; native transport is a fixture here."""

import json
import tempfile
import unittest

from local_profiles import _stale_response, dispatch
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
    def test_repeated_greeting_after_different_question(self):
        history = [{"question": "Hola", "answer": "Hola. ¿Cómo estás?"}]
        self.assertTrue(
            _stale_response(
                "Muy bien y vos cómo te sientes?", "¡Hola! ¿Cómo estás?", history
            )
        )
        self.assertFalse(_stale_response("Hola", "Hola. ¿Cómo estás?", history))
        self.assertFalse(
            _stale_response(
                "Cuánto es seis más seis",
                "12",
                [{"question": "Siete más cinco", "answer": "12"}],
            )
        )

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
            self.assertEqual(
                result["last"]["knowledge_verification"],
                {
                    "status": "unverified",
                    "method": "none",
                    "trace_integrity": "verified",
                    "eligible_for_knowledge_promotion": False,
                },
            )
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

    def test_symbolic_chat_receipt_skips_model_and_preserves_provenance(self):
        class Route:
            def query(self, text):
                return json.dumps(
                    {
                        "scope": "resident_symbolic_chat_v134",
                        "status": 11,
                        "proof_steps": 2,
                        "demand": 0,
                        "model_calls": 0,
                        "inference_permit": 0,
                    }
                )

        with tempfile.TemporaryDirectory() as root:
            transport = Transport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport, Route())
                )

            token = op(
                "", "localRegister", username="symbolic", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            result = op(
                token,
                "localSend",
                id=cid,
                text="¿cuadrado es un tipo de cuadrilatero?",
            )
            self.assertEqual(result["status"], "completed")
            self.assertEqual(
                result["turns"][-1]["provenance"], "rust-resident-symbolic"
            )
            self.assertIn("2 pasos de prueba", result["turns"][-1]["answer"])
            self.assertEqual(result["last"]["symbolic_receipt"]["model_calls"], 0)
            self.assertEqual(result["last"]["safety"], "approved")
            self.assertEqual(transport.prompts, [])
            self.assertEqual(
                op(token, "localHistory", id=cid)["turns"][-1]["provenance"],
                "rust-resident-symbolic",
            )

    def test_visible_history_excludes_empty_conversations(self):
        with tempfile.TemporaryDirectory() as root:

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            transport = Transport()
            token = op(
                "", "localRegister", username="history", password="test-only-pass"
            )["token"]
            empty = op(token, "localNew")["id"]
            active = op(token, "localNew")["id"]
            op(token, "localSend", id=active, text="Analiza el cielo azul.")
            rows = op(token, "localList", hide_empty=True)["conversations"]
            self.assertEqual([row["id"] for row in rows], [active])
            self.assertEqual(op(token, "localHistory", id=empty)["turns"], [])
            self.assertEqual(len(op(token, "localList")["conversations"]), 2)

    def test_history_overview_uses_authorized_previous_chats(self):
        with tempfile.TemporaryDirectory() as root:

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            transport = Transport()
            token = op(
                "", "localRegister", username="overview", password="test-only-pass"
            )["token"]
            for text, allowed in (
                ("Aprender bateria", True),
                ("Explorar el espacio", True),
                ("Clave ficticia privada", False),
            ):
                cid = op(token, "localNew")["id"]
                op(token, "localSend", id=cid, text=text, use_memory=allowed)
            cid = op(token, "localNew")["id"]
            result = op(
                token,
                "localSend",
                id=cid,
                text="Dame un resumen completo de todo lo que hemos hablado",
            )
            self.assertEqual(result["status"], "completed", result)
            answer = result["turns"][-1]["answer"]
            self.assertIn("2 mensajes en 2 chats", answer)
            self.assertIn("Aprender bateria", answer)
            self.assertIn("Explorar el espacio", answer)
            self.assertNotIn("Clave ficticia privada", answer)
            self.assertEqual(result["last"]["recall"]["state"], "history_overview")
            self.assertEqual(len(result["last"]["recall"]["sources"]), 2)

    def test_device_context_does_not_hallucinate(self):
        from local_profiles import _device_answer

        class Clock:
            def deviceClock(self):
                return json.dumps(
                    {
                        "year": 2026,
                        "month": 12,
                        "day": 5,
                        "hour": 12,
                        "minute": 6,
                        "timezone": "America/Bogota",
                    }
                )

        reply, source = _device_answer(
            "Cuéntame cómo está el clima hoy y qué día es", Clock()
        )
        self.assertIn("sábado 05/12/2026", reply)
        self.assertIn("No puedo comprobar el clima", reply)
        self.assertEqual(source, "android_device_clock+external_weather_unavailable")
        reply, source = _device_answer("¿Y estás viva?", None)
        self.assertIn("no soy un organismo vivo", reply)
        self.assertEqual(source, "operational_identity")
        reply, source = _device_answer("¿Qué día es hoy?", None)
        self.assertEqual(source, "device_clock_unavailable")
        self.assertNotIn("2026", reply)
        self.assertEqual(_device_answer("Explica la memoria", None), (None, None))

    def test_pv61_clock_followup_bypasses_generation(self):
        from local_profiles import _device_answer

        class ClockTransport(Transport):
            def __init__(self):
                super().__init__()
                self.clock_calls = 0
                self.fail_clock = False

            def deviceClock(self):
                self.clock_calls += 1
                if self.fail_clock:
                    raise RuntimeError("native clock unavailable")
                return json.dumps(
                    {
                        "year": 2026,
                        "month": 12,
                        "day": 11,
                        "hour": 11,
                        "minute": 56,
                        "timezone": "America/Bogota",
                    }
                )

        with tempfile.TemporaryDirectory() as root:
            transport = ClockTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="clock", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            first = op(token, "localSend", id=cid, text="¿Cómo está el clima hoy?")
            self.assertEqual(first["status"], "completed")
            self.assertEqual(transport.prompts, [])
            result = op(token, "localSend", id=cid, text="¿Y la hora y fecha?")
            self.assertEqual(result["status"], "completed", result)
            self.assertIn("viernes 11/12/2026, 11:56", result["turns"][-1]["answer"])
            self.assertEqual(
                result["last"]["device_context"],
                {"source": "android_device_clock", "native_generation": False},
            )
            self.assertEqual(result["last"]["hypothalamus"]["native_calls"], 0)
            self.assertEqual(transport.clock_calls, 1)
            self.assertEqual(transport.prompts, [])
            transport.fail_clock = True
            result = op(token, "localSend", id=cid, text="¿Y la hora y fecha?")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(
                result["last"]["device_context"]["source"], "device_clock_unavailable"
            )
            self.assertNotIn("11:56", result["turns"][-1]["answer"])
            self.assertEqual(transport.prompts, [])
            self.assertEqual(
                _device_answer(
                    "Explica la hora y fecha en una base de datos", transport
                ),
                (None, None),
            )

    def test_device_resources_are_measured(self):
        from local_profiles import _device_answer

        class Sensors:
            def metabolicSensors(self):
                return json.dumps({"ram_available_mb": 3072, "thermal": 2})

        reply, source = _device_answer("¿Cuánta RAM libre tienes?", Sensors())
        self.assertEqual(source, "android_resource_sensors")
        self.assertIn("3072 MiB", reply)
        self.assertIn("moderado", reply)
        self.assertEqual(
            _device_answer("¿Cómo están tus recursos?", None)[1],
            "resources_unavailable",
        )

    def test_short_stale_reply_retries_without_previous_context(self):
        class RepeatingTransport(Transport):
            def generate(self, system, prompt, limit):
                raw = json.loads(super().generate(system, prompt, limit))
                raw["response"] = "La manzana se recordaba de otro color."
                if "Explica la luna" in prompt and "manzana" not in prompt:
                    raw["response"] = "La Luna es un satélite natural."
                return json.dumps(raw)

        with tempfile.TemporaryDirectory() as root:
            transport = RepeatingTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op(
                "", "localRegister", username="repeat", password="test-only-pass"
            )["token"]
            cid = op(token, "localNew")["id"]
            first = op(token, "localSend", id=cid, text="Describe una manzana")
            self.assertEqual(first["status"], "completed")
            second = op(token, "localSend", id=cid, text="Explica la luna")
            self.assertEqual(second["status"], "completed", second)
            self.assertEqual(
                second["turns"][-1]["answer"], "La Luna es un satélite natural."
            )
            self.assertTrue(second["last"]["context_retry"]["accepted"])
            self.assertNotIn("manzana", transport.prompts[-1])
            third = op(token, "localSend", id=cid, text="Describe un planeta")
            self.assertEqual(third["status"], "blocked", third)
            self.assertIsNone(third["turns"][-1]["answer"])
            self.assertEqual(third["last"]["reason"], "stale_context_response")

    def test_echo_retry_changes_prompt_and_does_not_bypass_verification(self):
        class EchoTransport(Transport):
            def __init__(self):
                super().__init__()
                self.persistent = False

            def generate(self, system, prompt, limit):
                raw = json.loads(super().generate(system, prompt, limit))
                if system.startswith("Analiza el mensaje. Devuelve solo JSON:"):
                    raw["response"] = '{"intent":"conversation","tone":"neutral"}'
                elif self.persistent or "Contexto previo" in prompt:
                    raw["response"] = "¿Qué es un satélite?"
                else:
                    raw["response"] = "Un cuerpo que orbita otro cuerpo."
                return json.dumps(raw)

        with tempfile.TemporaryDirectory() as root:
            transport = EchoTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            token = op("", "localRegister", username="echo", password="test-only-pass")[
                "token"
            ]
            cid = op(token, "localNew")["id"]
            question = "Qué es un satélite?"
            result = op(token, "localSend", id=cid, text=question)
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(len(transport.prompts), 3)
            self.assertEqual(transport.prompts[-1], question)
            self.assertTrue(result["last"]["context_retry"]["compact_prompt"])
            self.assertEqual(result["last"]["hypothalamus"]["native_calls"], 0)
            self.assertEqual(result["last"]["trace_integrity"], "verified")

            transport.persistent = True
            transport.prompts.clear()
            result = op(token, "localSend", id=cid, text=question)
            self.assertEqual(result["status"], "blocked")
            self.assertIsNone(result["turns"][-1]["answer"])
            self.assertEqual(result["last"]["reason"], "response_echo")
            self.assertEqual(len(transport.prompts), 3)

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
                dispatch(root, token, "localDiagnostic", '{"command":"lab.storage"}')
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


class NomicEvidenceTests(unittest.TestCase):
    def test_evidence_is_persisted_and_owner_scoped(self):
        class NomicTransport:
            def nomicProbe(self):
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": "b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22",
                        "dimension": 768,
                        "cases": [{"pass": True} for _ in range(14)],
                    }
                )

        with tempfile.TemporaryDirectory() as root:
            transport = NomicTransport()

            def op(token, name, **values):
                return json.loads(
                    dispatch(root, token, name, json.dumps(values), transport)
                )

            a = op("", "localRegister", username="alice", password="passphrase-123")[
                "token"
            ]
            self.assertTrue(op(a, "localStatus")["nomic_diagnostic_available"])
            self.assertIsNone(op(a, "localStatus")["nomic_diagnostic"])
            self.assertEqual(
                op(a, "localDiagnostic", command="lab.nomic")["status"], "PASS"
            )
            op(a, "localLogout")
            b = op("", "localRegister", username="bob", password="passphrase-456")[
                "token"
            ]
            self.assertIsNone(op(b, "localStatus")["nomic_diagnostic"])
            a = op("", "localLogin", username="alice", password="passphrase-123")[
                "token"
            ]
            status = op(a, "localStatus")
            self.assertEqual(status["nomic_diagnostic"]["status"], "PASS")
            self.assertFalse(status["semantic_recall"])
            self.assertEqual(op(a, "localList")["conversations"], [])


if __name__ == "__main__":
    unittest.main()
