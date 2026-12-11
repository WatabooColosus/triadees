"""PV52 CPU transport boundary using generated mobile sources and fixtures."""

import json
import unittest

from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)


class CpuBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {
            "status": "PASS",
            "model_sha256": MODEL_SHA,
            "cpu_threads": 2,
            "gpu_layers": 0,
            "context": 1024,
            "response": "blue",
            "generated_tokens": 1,
            "prompt_tokens": 30,
        }
        self.calls = 0
        self.provider = AndroidNativeProvider(self.transport)

    def transport(self, system, prompt, limit):
        self.calls += 1
        return json.dumps(self.receipt)

    def generate(self, options=None):
        return self.provider.generate(MODEL, "Color of the sky?", "Answer.", options)

    def test_legacy_cpu_and_explicit_cpu(self):
        self.assertTrue(self.generate().ok)
        self.receipt.update(execution_backend="cpu", offload_observed=False)
        self.assertTrue(self.generate().ok)
        self.assertTrue(self.provider.health()["native_generation_observed"])
        self.assertFalse(self.provider.health()["accelerator_admitted"])

    def test_accelerator_and_ambiguous_receipts_rejected(self):
        original = self.receipt.copy()
        for change in (
            {"gpu_layers": 25},
            {"gpu_layers": False},
            {"gpu_layers": 0.0},
            {"context": 1024.0},
            {"execution_backend": "htp"},
            {"execution_backend": "opencl"},
            {"execution_backend": "vulkan"},
            {"execution_backend": None},
            {"offload_observed": True},
            {"offload_observed": 0},
            {"offload_observed": None},
        ):
            with self.subTest(change=change):
                self.receipt = {**original, **change}
                self.assertFalse(self.generate().ok)
                self.assertFalse(self.provider.health()["native_generation_observed"])

    def test_invalid_options_do_not_call_transport(self):
        for options in (
            {"num_gpu": False},
            {"num_gpu": 0.0},
            {"num_gpu": 1},
            {"num_thread": 2.0},
            {"num_ctx": 1024.0},
            {"temperature": False},
        ):
            with self.subTest(options=options):
                self.assertFalse(self.generate(options).ok)
        self.assertEqual(self.calls, 0)


if __name__ == "__main__":
    unittest.main()
