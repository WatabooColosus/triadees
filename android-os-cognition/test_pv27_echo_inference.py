"""Exercise real provider validation with an explicitly synthetic transport."""

import json
import unittest
from unittest.mock import patch

from echo_inference_lab import measure_echo_case

from triade.models.android_native_provider import MODEL_SHA, AndroidNativeProvider


class EchoInferenceTests(unittest.TestCase):
    def test_three_phases_and_no_rule_fallback(self):
        calls = []
        labels = iter(["NO", "SI", "NO", "invalid", "SI"])

        def transport(system, prompt, limit):
            calls.append((system, prompt, limit))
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
        with (
            patch("socket.socket.connect", side_effect=AssertionError("network")),
            patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
        ):
            baseline = measure_echo_case(provider, "echo-1", phase="baseline")
            assisted = measure_echo_case(provider, "echo-1", phase="assisted")
            repeat = measure_echo_case(provider, "echo-1", phase="unassisted_repeat")
            invalid = measure_echo_case(provider, "echo-1", phase="baseline")
            negative = measure_echo_case(provider, "echo-3", phase="assisted")
        self.assertFalse(baseline["passed"])
        self.assertTrue(assisted["passed"])
        self.assertFalse(repeat["passed"])
        self.assertEqual(invalid["status"], "unscorable")
        self.assertFalse(invalid["passed"])
        self.assertFalse(negative["passed"])
        self.assertEqual(len(calls), 5)
        self.assertEqual(calls[0], calls[2])
        self.assertEqual(calls[0][1], calls[1][1])
        self.assertNotIn("Lección:", calls[0][0])
        self.assertIn("Lección:", calls[1][0])
        self.assertTrue(assisted["curriculum_sha256"])
        self.assertIsNone(repeat["curriculum_sha256"])
        for result in (baseline, assisted, repeat, invalid, negative):
            self.assertFalse(result["native_execution_attested"])
            self.assertFalse(result["weights_updated"])
            self.assertFalse(result["learning_demonstrated"])
            self.assertFalse(result["promotion_allowed"])
        broken = AndroidNativeProvider(lambda *args: '{"status":"FAIL"}')
        result = measure_echo_case(broken, "echo-1", phase="assisted")
        self.assertFalse(result["generation_ok"])
        self.assertEqual(result["status"], "unscorable")
        self.assertFalse(result["passed"])
        with self.assertRaises(ValueError):
            measure_echo_case(provider, "unknown", phase="baseline")
        self.assertEqual(len(calls), 5)
        print("PV27_ECHO_INFERENCE_PASS fixture=true native=false learned=false")
