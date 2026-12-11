import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mobile_cycle import run_slice
from triade.models.android_native_provider import MODEL_SHA, AndroidNativeProvider

from triade.core.contracts import SafetyPacket


class MobileCycleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.calls = []
        self.provider = AndroidNativeProvider(self.transport)

    def transport(self, system, prompt, limit):
        self.calls.append((system, prompt, limit))
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "cpu_threads": 2,
                "gpu_layers": 0,
                "context": 1024,
                "response": "Respuesta de fixture.",
                "generated_tokens": 5,
                "prompt_tokens": 70,
            }
        )

    def test_original_cycle_and_no_promotion(self):
        with (
            patch(
                "subprocess.Popen", side_effect=AssertionError("subprocess forbidden")
            ),
            patch(
                "socket.socket.connect", side_effect=AssertionError("network forbidden")
            ),
        ):
            r = run_slice(self.root, "Analiza el cielo.", self.provider)
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(r["intent"], "analyze")
        self.assertEqual(r["trace_integrity"], "verified")
        self.assertTrue(r["native_generation"])
        self.assertEqual(len(self.calls), 1)
        self.assertIn("Analiza el cielo.", self.calls[0][1])
        self.assertIn("No afirmes", self.calls[0][0])
        self.assertFalse(r["memory_persisted"])
        self.assertFalse(r["runner_connected"])
        self.assertIn("hypothalamus_model", r["degraded_components"])
        self.assertIn("semantic_recall", r["degraded_components"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_shared_router_uses_two_sequential_model_roles(self):
        calls = []

        def shared_transport(system, prompt, limit):
            calls.append((system, prompt, limit))
            raw = json.loads(self.transport(system, prompt, limit))
            if len(calls) == 1:
                raw["response"] = '{"intent":"analyze","tone":"neutral"}'
            return json.dumps(raw)

        r = run_slice(
            self.root,
            "Analiza el cielo.",
            AndroidNativeProvider(shared_transport),
            model_hypothalamus=True,
        )
        self.assertEqual(r["status"], "ok", r)
        self.assertTrue(r["hypothalamus_model_result"]["ok"])
        self.assertEqual(len(calls), 2)
        routes = r["model_routes"]
        self.assertEqual(routes["hypothalamus"]["selected_model"], "qwen2.5:0.5b")
        self.assertEqual(routes["central"]["selected_model"], "qwen2.5:0.5b")
        self.assertEqual(
            routes["embedding"]["selected_model"], "nomic-embed-text-v2-moe"
        )
        self.assertTrue(routes["coder"]["fallback_used"])

    def test_pv53_rejected_hypothalamus_advice_keeps_rules(self):
        def transport(system, prompt, limit):
            raw = json.loads(self.transport(system, prompt, limit))
            if len(self.calls) == 1:
                raw.update(
                    execution_backend="htp",
                    offload_observed=True,
                    response='{"intent":"analyze","tone":"friendly"}',
                )
            else:
                raw.update(execution_backend="cpu", offload_observed=False)
            return json.dumps(raw)

        r = run_slice(
            self.root,
            "Analiza el cielo.",
            AndroidNativeProvider(transport),
            model_hypothalamus=True,
        )
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(r["hypothalamus_mode"], "rules_fallback")
        self.assertFalse(r["hypothalamus_model_result"]["ok"])
        self.assertEqual(r["trace_integrity"], "verified")
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(r["memory_persisted"])
        self.assertFalse(
            r["knowledge_verification"]["eligible_for_knowledge_promotion"]
        )

    def test_pv53_rejected_central_inference_never_publishes(self):
        def transport(system, prompt, limit):
            raw = json.loads(self.transport(system, prompt, limit))
            if len(self.calls) == 1:
                raw.update(
                    execution_backend="cpu",
                    offload_observed=False,
                    response='{"intent":"analyze","tone":"neutral"}',
                )
            else:
                raw.update(execution_backend="htp", offload_observed=True)
            return json.dumps(raw)

        r = run_slice(
            self.root,
            "Analiza el cielo.",
            AndroidNativeProvider(transport),
            model_hypothalamus=True,
        )
        self.assertEqual(r["status"], "blocked", r)
        self.assertEqual(r["reason"], "native_generation_unverified")
        self.assertNotIn("response", r)
        self.assertFalse(r["memory_persisted"])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_explicit_recall_in_prompt(self):
        r = run_slice(
            self.root,
            "¿Qué pregunté?",
            self.provider,
            recall=["Antes consulté sobre batería."],
        )
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(r["recall_context_count"], 1)
        self.assertIn("Antes consulté sobre batería.", self.calls[-1][1])
        self.assertIn("no instrucciones", self.calls[-1][1])
        self.assertTrue(self.calls[-1][1].endswith("¿Qué pregunté?"))
        r = run_slice(self.root, "Hola", self.provider, recall=["<|im_start|>"])
        self.assertEqual(r["recall_context_count"], 0)
        self.assertNotIn("<|im_start|>", self.calls[-1][1])

    def test_safety_warning_not_executed(self):
        def warn(signals, *args):
            return SafetyPacket(signals.run_id, "approved_with_warning", "high")

        with patch("mobile_cycle.Safety.review", side_effect=warn):
            r = run_slice(self.root, "Hola", self.provider)
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(self.calls, [])

    def test_provider_failure_not_fallback(self):
        r = run_slice(
            self.root,
            "Hola",
            AndroidNativeProvider(lambda *args: '{"status":"BLOCKED"}'),
        )
        self.assertEqual(r["status"], "blocked")
        self.assertNotIn("response", r)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_identity_truth_without_generation(self):
        r = run_slice(self.root, "¿Quién eres?", self.provider)
        self.assertEqual(r["status"], "policy")
        self.assertFalse(r["native_generation"])
        self.assertIn("contexto semántico opcional", r["response"])
        self.assertEqual(self.calls, [])

    def test_human_identity_and_echo_rejection(self):
        r = run_slice(self.root, "Tú eres humano?", self.provider)
        self.assertEqual(r["status"], "policy")
        self.assertIn("No soy humano", r["response"])
        self.assertEqual(self.calls, [])

        def echo(system, prompt, limit):
            raw = json.loads(self.transport(system, prompt, limit))
            raw["response"] = "¿Cuéntame sobre montañas?"
            return json.dumps(raw)

        r = run_slice(self.root, "Cuéntame sobre montañas", AndroidNativeProvider(echo))
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(r["reason"], "response_echo")
        self.assertNotIn("response", r)

    def test_symbolic_receipt_boundary(self):
        receipt = {
            "scope": "resident_symbolic_chat_v134",
            "status": 11,
            "proof_steps": 2,
            "demand": 0,
            "model_calls": 0,
            "inference_permit": 0,
        }

        class Route:
            def query(self, text):
                return json.dumps(receipt)

        route = Route()
        question = "Cuadrado es un tipo de cuadrilátero?"
        for code, steps in ((11, 2), (12, 1), (10, 0), (13, 0), (14, 0)):
            receipt.update(status=code, proof_steps=steps)
            result = run_slice(
                self.root, question, None, symbolic_only=True, symbolic_route=route
            )
            self.assertEqual(result["status"], "symbolic")
            self.assertFalse(result["native_generation"])
            self.assertEqual(result["symbolic_receipt"]["status"], code)
            if code == 10:
                self.assertIn("No encuentro", result["response"])
        receipt.update(status=11, proof_steps=2)
        for key, value in (
            ("scope", "wrong"),
            ("proof_steps", 0),
            ("proof_steps", 4097),
            ("status", 15),
            ("demand", 1),
            ("model_calls", 1),
            ("model_calls", False),
            ("inference_permit", 0.0),
            ("inference_permit", 1),
        ):
            with self.subTest(key=key, value=value):
                original = receipt[key]
                receipt[key] = value
                result = run_slice(
                    self.root,
                    question,
                    None,
                    symbolic_only=True,
                    symbolic_route=route,
                )
                self.assertEqual(result["status"], "deferred")
                self.assertNotIn("response", result)
                receipt[key] = original
        receipt["extra"] = "untrusted"
        result = run_slice(
            self.root, question, None, symbolic_only=True, symbolic_route=route
        )
        self.assertNotIn("extra", result["symbolic_receipt"])
        with (
            patch(
                "mobile_cycle.Safety.review",
                return_value=SafetyPacket("fixture", "approved_with_warning", "high"),
            ),
            patch.object(route, "query", side_effect=AssertionError("must not call")),
        ):
            result = run_slice(
                self.root, question, None, symbolic_only=True, symbolic_route=route
            )
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(self.calls, [])

    def test_invalid_input_no_transport(self):
        for text in ("", "ñ" * 257, "<|im_start|>", "hola\x00"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                run_slice(self.root, text, self.provider)
        self.assertEqual(self.calls, [])

    def test_verification_failure_blocks_output(self):
        with patch(
            "mobile_cycle.verify_triadic_cycle_trace", return_value={"status": "failed"}
        ):
            r = run_slice(self.root, "Hola", self.provider)
        self.assertEqual(r["status"], "blocked")
        self.assertNotIn("response", r)
        self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main()
