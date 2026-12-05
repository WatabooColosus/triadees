"""Synthetic vectors test storage mathematics, not Nomic inference."""

import tempfile
import unittest

from semantic_index import DIMENSION, SemanticIndex

MODEL = "a" * 64
OTHER = "b" * 64
TEXT = "c" * 64


def basis(i):
    return [float(j == i) for j in range(DIMENSION)]


class SemanticIndexTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.index = SemanticIndex(self.root.name)

    def test_rank_and_reopen(self):
        self.index.store("alice", "a", MODEL, TEXT, basis(0))
        self.index.store("alice", "b", MODEL, TEXT, basis(1))
        result = SemanticIndex(self.root.name).recall("alice", MODEL, basis(0))
        self.assertEqual([r["source"] for r in result], ["a", "b"])
        self.assertAlmostEqual(result[0]["score"], 1.0)

    def test_owner_and_model_isolation(self):
        self.index.store("alice", "a", MODEL, TEXT, basis(0))
        self.assertEqual(self.index.recall("bob", MODEL, basis(0)), [])
        self.assertEqual(self.index.recall("alice", OTHER, basis(0)), [])

    def test_bad_vectors_rejected(self):
        for vector in ([1.0], [0.0] * DIMENSION, [float("nan")] * DIMENSION):
            with self.assertRaises(ValueError):
                self.index.store("alice", "a", MODEL, TEXT, vector)

    def test_remove_is_owner_scoped(self):
        for owner in ("alice", "bob"):
            self.index.store(owner, "a", MODEL, TEXT, basis(0))
        self.assertEqual(self.index.remove("alice", "a"), 1)
        self.assertEqual(self.index.recall("alice", MODEL, basis(0)), [])
        self.assertEqual(len(self.index.recall("bob", MODEL, basis(0))), 1)

    def test_replaces_same_source_without_duplication(self):
        self.index.store("alice", "a", MODEL, TEXT, basis(0))
        self.index.store("alice", "a", MODEL, OTHER, basis(1))
        result = self.index.recall("alice", MODEL, basis(1))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["text_sha"], OTHER)
        self.assertAlmostEqual(result[0]["score"], 1.0)
