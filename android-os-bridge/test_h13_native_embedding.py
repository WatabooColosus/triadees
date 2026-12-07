"""Host contract fixtures, not native inference evidence."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

name = "triade.models.android_native_provider"
spec = importlib.util.spec_from_file_location(
    name, Path(__file__).with_name("android_native_provider.py")
)
provider = importlib.util.module_from_spec(spec)
sys.modules[name] = provider
spec.loader.exec_module(provider)


class NativeEmbeddingContract(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.vector = [1.0] + [0.0] * 767
        self.result = {
            "status": "PASS",
            "model_sha256": provider.EMBEDDING_SHA,
            "vector": self.vector,
        }

    def transport(self, role, text):
        self.calls.append((role, text))
        return json.dumps(self.result)

    def create(self):
        return provider.AndroidNativeProvider(
            lambda *args: "", embedding_transport=self.transport
        )

    def test_opt_in_and_explicit_role(self):
        p = self.create()
        self.assertTrue(p.health()["embeddings_supported"])
        self.assertFalse(p.health()["native_embedding_observed"])
        self.assertFalse(p.embed(provider.EMBEDDING_MODEL, "hola").ok)
        self.assertEqual(self.calls, [])
        result = p.embed(provider.EMBEDDING_MODEL, ["hola", "mundo"], role="document")
        self.assertTrue(result.ok)
        self.assertEqual(result.dimensions, 768)
        self.assertEqual(self.calls, [("document", "hola"), ("document", "mundo")])
        self.assertTrue(p.health()["native_embedding_observed"])
        self.assertNotIn("embeddings", result.to_dict())

    def test_legacy_provider_stays_unavailable(self):
        p = provider.AndroidNativeProvider(lambda *args: "")
        self.assertFalse(p.health()["embeddings_supported"])
        self.assertFalse(p.embed(provider.EMBEDDING_MODEL, "hola", role="query").ok)

    def test_rejects_bad_identity_and_vectors(self):
        for patch in (
            {"model_sha256": "wrong"},
            {"vector": [0.0] * 768},
            {"vector": [True] + [0.0] * 767},
            {"vector": [float("nan")] * 768},
            {"vector": [1.0]},
            {"status": "BLOCKED"},
        ):
            with self.subTest(patch=list(patch)):
                saved = self.result
                self.result = {**saved, **patch}
                p = self.create()
                result = p.embed(provider.EMBEDDING_MODEL, "hola", role="query")
                self.assertFalse(result.ok)
                self.assertEqual(result.embeddings, [])
                self.assertFalse(p.health()["native_embedding_observed"])
                self.result = saved

    def test_same_instance_slot_and_release(self):
        p = self.create()
        with p._lock:
            self.assertFalse(p.embed(provider.EMBEDDING_MODEL, "hola", role="query").ok)
        self.assertTrue(p.embed(provider.EMBEDDING_MODEL, "hola", role="query").ok)

    def test_bad_input_never_calls_transport(self):
        p = self.create()
        for value in ("", "a" * 513, "a\\x00b", [], ["a"] * 9):
            self.assertFalse(p.embed(provider.EMBEDDING_MODEL, value, role="query").ok)
        self.assertFalse(
            p.embed(provider.EMBEDDING_MODEL, "hola", role="query", dimensions=384).ok
        )
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
