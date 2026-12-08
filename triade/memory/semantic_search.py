"""Búsqueda por similitud semántica · Tríade Ω 1.9C/2.0.

Vectoriza una consulta con el mismo modelo usado para documentos persistidos y
calcula similitud coseno. 2.0: soporte para embeddings locales con sentence-transformers.
"""

from __future__ import annotations

import math
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from typing import Any

from triade.models.model_provider import ModelProvider
from triade.models.ollama_client import OllamaClient

from .semantic_embedding_engine import SemanticEmbeddingEngine
from .semantic_store import SemanticMemoryStore


@dataclass(slots=True)
class SemanticMatch:
    document_id: str
    similarity: float
    embedding_model: str
    dimensions: int
    domain: str
    content: str
    source_type: str
    source_ref: str | None
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SemanticSearchEngine:
    """Busca documentos cercanos a una consulta mediante similitud coseno."""

    def __init__(
        self,
        store: SemanticMemoryStore | None = None,
        client: ModelProvider | None = None,
        embedding_engine: SemanticEmbeddingEngine | None = None,
        *,
        batch_size: int | None = None,
    ) -> None:
        if batch_size is not None and (
            type(batch_size) is not int or not 1 <= batch_size <= 256
        ):
            raise ValueError("embedding batch size must be in 1..256")
        self.batch_size = batch_size
        self.store = store or SemanticMemoryStore()
        self.client = client or OllamaClient()
        self.embedding_engine = embedding_engine or SemanticEmbeddingEngine(
            store=self.store, client=self.client
        )

    def _vectorize_query(
        self, query: str, model: str | None = None
    ) -> tuple[list[float] | None, str | None, str | None]:
        selection = self.embedding_engine.select_model(requested_model=model)
        selected_model = selection.get("selected_model")
        provider = selection.get("provider", "ollama")
        if not selection.get("ok") or not selected_model:
            return None, None, selection.get("error")

        if provider == "local":
            local = self.embedding_engine._get_local_provider()
            if not local:
                return None, None, "Proveedor local no disponible"
            try:
                vector = local.embed(query)
                return vector, selected_model, None
            except (
                OSError,
                ImportError,
                RuntimeError,
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
            ) as exc:
                return None, None, str(exc)
        else:
            query_result = self.client.embed(str(selected_model), query)
            if not query_result.ok or not query_result.embeddings:
                return (
                    None,
                    None,
                    query_result.error or "No se pudo vectorizar la consulta.",
                )
            return query_result.embeddings[0], selected_model, None

    def search(
        self,
        query: str,
        model: str | None = None,
        limit: int = 5,
        min_similarity: float = -1.0,
        domain: str | None = None,
    ) -> dict[str, Any]:
        normalized_query = self.store.normalize_content(query)
        if not normalized_query:
            return {
                "status": "failed",
                "error": "La consulta semántica no puede estar vacía.",
                "results": [],
            }
        if limit < 1 or limit > 50:
            return {
                "status": "failed",
                "error": "limit debe estar entre 1 y 50.",
                "results": [],
            }
        if min_similarity < -1.0 or min_similarity > 1.0:
            return {
                "status": "failed",
                "error": "min_similarity debe estar entre -1 y 1.",
                "results": [],
            }

        query_vector, selected_model, error = self._vectorize_query(
            normalized_query, model
        )
        if query_vector is None:
            return {
                "status": "failed",
                "error": error,
                "results": [],
            }

        query_dimensions = len(query_vector)
        source = (
            self.store.stream_embeddings(self.batch_size)
            if self.batch_size is not None
            else nullcontext(self.store.list_embeddings())
        )
        candidate_count = 0
        matching_count = 0
        skipped_model = 0
        ranked: list[SemanticMatch] = []
        skipped_dimensions = 0
        skipped_missing_document = 0

        with source as embeddings:
            for embedding in embeddings:
                if embedding.get("embedding_model") != selected_model:
                    skipped_model += 1
                    continue
                candidate_count += 1
                vector = embedding.get("vector", [])
                if len(vector) != query_dimensions:
                    skipped_dimensions += 1
                    continue
                document = self.store.get_document(str(embedding["document_id"]))
                if not document:
                    skipped_missing_document += 1
                    continue
                if domain and document.get("domain") != domain:
                    continue
                similarity = self.cosine_similarity(query_vector, vector)
                if similarity < min_similarity:
                    continue
                matching_count += 1
                ranked.append(
                    SemanticMatch(
                        document_id=str(document["document_id"]),
                        similarity=round(similarity, 6),
                        embedding_model=str(selected_model),
                        dimensions=len(vector),
                        domain=str(document.get("domain") or "general"),
                        content=str(document.get("content") or ""),
                        source_type=str(document.get("source_type") or "manual"),
                        source_ref=document.get("source_ref"),
                        metadata=dict(document.get("metadata") or {}),
                    )
                )
                # Stable sorting preserves the first occurrence on ties.
                ranked.sort(key=lambda item: item.similarity, reverse=True)
                if len(ranked) > limit:
                    ranked.pop()

        return {
            "status": "ok",
            "mode": "semantic-similarity-search-2.0",
            "query": normalized_query,
            "model": selected_model,
            "query_dimensions": len(query_vector),
            "candidate_embeddings": candidate_count,
            "matching_candidates": matching_count,
            "skipped_model": skipped_model,
            "skipped_dimensions": skipped_dimensions,
            "skipped_missing_document": skipped_missing_document,
            "limit": limit,
            "min_similarity": min_similarity,
            "domain": domain,
            "results": [item.to_dict() for item in ranked],
            "runner_integration": "active_2.0",
        }

    @staticmethod
    def cosine_similarity(left: list[float], right: list[float]) -> float:
        if not left or not right or len(left) != len(right):
            raise ValueError(
                "Los vectores deben tener la misma dimensión y no estar vacíos."
            )
        dot = sum(a * b for a, b in zip(left, right))
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if left_norm <= 0 or right_norm <= 0:
            raise ValueError("Los vectores no pueden tener norma cero.")
        return dot / (left_norm * right_norm)
