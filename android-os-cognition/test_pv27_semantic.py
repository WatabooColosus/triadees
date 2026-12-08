"""Canonical vector ranking and governed recall using synthetic vectors only."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.db import connection_metrics
from triade.memory.mobile_semantic import create_mobile_semantic
from triade.memory.semantic_search import SemanticSearchEngine
from triade.models.ollama_client import EmbeddingResult


class FixtureProvider:
    provider = "synthetic_fixture"
    available = True

    def health(self):
        return {"ok": self.available, "models": ["fixture-vector"]}

    def embed(self, model, input_text):
        return EmbeddingResult(
            ok=True, model=model, embeddings=[[1.0, 0.0]], provider=self.provider
        )


class MobileSemanticTests(unittest.TestCase):
    def test_explicit_provider_and_governed_recall(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("triade.memory.semantic_search.OllamaClient") as desktop_search,
            patch(
                "triade.memory.semantic_embedding_engine.OllamaClient"
            ) as desktop_embed,
            patch("socket.socket.connect", side_effect=AssertionError("network")),
            patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
        ):
            db = Path(tmp) / "semantic.sqlite3"
            baseline = connection_metrics()["open_connections"]
            provider = FixtureProvider()
            search, governance = create_mobile_semantic(db, provider, "fixture-vector")
            self.assertFalse(search.embedding_engine.use_local_fallback)
            stable = search.store.upsert_document(
                "accepted observation", status="stable", source_ref="fixture:stable"
            )
            candidate = search.store.upsert_document(
                "unverified observation",
                status="candidate",
                source_ref="fixture:candidate",
            )
            for document in (stable, candidate):
                event = search.embedding_engine.embed_document(document.document_id)
                self.assertTrue(event.ok, event)
                self.assertEqual(event.dimensions, 2)
            bodega = Bodega(db_path=db, semantic_search_engine=search)
            packet = InputPacket("pvfixture", source="synthetic_lab")
            recall = bodega.recall(packet, semantic_recall_enabled=True)
            self.assertEqual(len(recall.semantic_matches), 2)
            memory = governance.govern_memory(recall)
            self.assertEqual(
                {item["document_id"] for item in memory.semantic_matches},
                {stable.document_id},
            )
            self.assertEqual(
                memory.semantic_recall["governance"]["quarantined_vector_matches"], 1
            )
            provider.available = False
            failed = search.search("pvfixture")
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(failed["results"], [])
            desktop_search.assert_not_called()
            desktop_embed.assert_not_called()
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_SEMANTIC_PASS synthetic=true native=false production=false")

    def test_batched_top_k_matches_unbounded_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "ranking.sqlite3"
            baseline = connection_metrics()["open_connections"]
            provider = FixtureProvider()
            search, _ = create_mobile_semantic(db, provider, "fixture-vector")
            for index in range(96):
                document = search.store.upsert_document(
                    f"fixture observation {index}",
                    domain="odd" if index % 2 else "even",
                )
                search.store.store_embedding(
                    document.document_id,
                    "fixture-vector",
                    [float(index + 1), 1.0],
                )
                if index % 8 == 0:
                    search.store.store_embedding(
                        document.document_id, "other-model", [1.0, 0.0]
                    )
            reference = SemanticSearchEngine(
                store=search.store,
                client=provider,
                embedding_engine=search.embedding_engine,
            )
            expected = reference.search("fixture", limit=5, domain="even")
            with patch.object(
                search.store, "list_embeddings", side_effect=AssertionError("bulk")
            ):
                actual = search.search("fixture", limit=5, domain="even")
            self.assertEqual(actual, expected)
            self.assertEqual(actual["candidate_embeddings"], 96)
            self.assertEqual(actual["matching_candidates"], 48)
            self.assertEqual(actual["skipped_model"], 12)
            self.assertEqual(len(actual["results"]), 5)
            with (
                self.assertRaises(RuntimeError),
                search.store.stream_embeddings(2) as rows,
            ):
                next(rows)
                raise RuntimeError("interrupted scan")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_SEMANTIC_BATCH_PASS rows=108 batch=32 top_k=5 production=false")
