"""Explicit semantic provider composition; no implicit desktop clients."""

from pathlib import Path

from triade.models.model_provider import ModelProvider

from .semantic_embedding_engine import SemanticEmbeddingEngine
from .semantic_governance import SemanticMemoryGovernance
from .semantic_search import SemanticSearchEngine
from .semantic_store import SemanticMemoryStore


def create_mobile_semantic(
    db_path: Path, client: ModelProvider, model: str
) -> tuple[SemanticSearchEngine, SemanticMemoryGovernance]:
    if client is None or not isinstance(model, str) or not model.strip():
        raise ValueError("explicit embedding provider and model required")
    store = SemanticMemoryStore(db_path=db_path)
    engine = SemanticEmbeddingEngine(
        store=store,
        client=client,
        preferred_models=[model],
        use_local_fallback=False,
    )
    search = SemanticSearchEngine(
        store=store, client=client, embedding_engine=engine, batch_size=32
    )
    return search, SemanticMemoryGovernance(db_path=db_path)
