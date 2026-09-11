"""
Sub 1.1.4 — Shared adapter interface wrapping the three vector DB
implementations (src/vector_store.py, src/vector_store_qdrant.py,
src/vector_store_pgvector.py) behind a common connect/upsert/query
shape, so the comparison runner treats all three uniformly.

As of 1.2.3: same self-registering registry pattern as src/chunking.py
and src/embeddings.py, for consistency. Concrete adapters live in
src/vector_store_adapters/ and register themselves via @register_adapter
on import — adding a new vector DB never requires editing this file.

Each adapter takes an EmbeddingProvider explicitly (constructor arg),
since embedder.dimension now varies by provider rather than being a
fixed 384 — connect() creates/gets the DB-native collection/table sized
for that embedder's dimension.
"""

from __future__ import annotations

from src.chunking import Chunk
from src.embeddings import EmbeddingProvider


class VectorDBAdapter:
    """Common interface all vector DB adapters implement."""

    name: str

    def __init__(self, embedder: EmbeddingProvider):
        self.embedder = embedder

    def connect(self) -> None:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError

    def upsert(self, chunks: list[Chunk]) -> int:
        raise NotImplementedError

    def query(self, query_text: str, k: int = 3) -> dict:
        raise NotImplementedError


# Populated by side effect when adapter modules are imported via
# @register_adapter — never edited directly, never hardcoded here.
_ADAPTERS: dict[str, type[VectorDBAdapter]] = {}


def register_adapter(name: str):
    """Decorator — any VectorDBAdapter subclass using this registers
    itself under `name`. New adapters never require editing this file;
    they just need their module imported once
    (see vector_store_adapters/__init__.py)."""

    def decorator(cls: type[VectorDBAdapter]) -> type[VectorDBAdapter]:
        if name in _ADAPTERS:
            raise ValueError(f"Vector DB adapter '{name}' already registered")
        cls.name = name
        _ADAPTERS[name] = cls
        return cls

    return decorator


def get_all_adapters(embedder: EmbeddingProvider) -> list[VectorDBAdapter]:
    """Fresh instance of every registered adapter — fresh instances
    avoid any accidental state leaking between runs. All returned
    adapters share the SAME embedder instance, so a comparison run is
    apples-to-apples (same model, same dimension) across DBs.

    Requires src.vector_store_adapters to have been imported first (so
    registration has happened).
    """
    return [cls(embedder) for cls in _ADAPTERS.values()]


def get_adapter(name: str, embedder: EmbeddingProvider) -> VectorDBAdapter:
    """Resolve a single adapter by name — for callers that want one
    specific DB rather than the full comparison set."""
    try:
        adapter_cls = _ADAPTERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown vector DB adapter '{name}'. Available: {list(_ADAPTERS)}"
        ) from None
    return adapter_cls(embedder)
