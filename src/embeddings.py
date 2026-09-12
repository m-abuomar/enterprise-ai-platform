"""
Embeddings core: the EmbeddingProvider interface and a self-registering
provider registry — same pattern as src/chunking.py, for consistency.

Two providers exist (see src/embedding_providers/):
  - sentence_transformers: production default, all-MiniLM-L6-v2, 384-dim.
    Matches existing Chroma/Qdrant/pgvector collections from Story 1.1.
  - ollama: nomic-embed-text, 768-dim. Comparison/experimentation only —
    NOT compatible with existing collections without a full re-index.
    See notes/embeddings-chunking-overview.md for the dimensionality
    mismatch this sub-task flagged in 1.2.2.

Every provider uses an explicit client, constructed in __init__ — no
implicit global state, no lazy module-level singleton (this retires
document_loader.py's get_embedding_model() pattern, which was flagged
in 1.2.2 notes as exactly the pattern to move away from).
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """Common interface every embedding provider implements."""

    name: str

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Output vector size for this provider's model — downstream
        code (vector_store.py) validates this against a collection's
        expected dimensionality before upserting."""
        raise NotImplementedError

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts, returning one vector per input,
        in the same order. Batched by default — callers should not
        need to loop and call this one text at a time."""
        raise NotImplementedError

    def embed_one(self, text: str) -> list[float]:
        """Convenience wrapper for the common single-text case."""
        return self.embed([text])[0]


# Populated by side effect when provider modules are imported via
# @register_provider — never edited directly, never hardcoded here.
_PROVIDERS: dict[str, type[EmbeddingProvider]] = {}


def register_provider(name: str):
    """Decorator — any EmbeddingProvider subclass using this registers
    itself under `name`. Adding a new provider never requires editing
    this file — see src/embedding_providers/__init__.py."""

    def decorator(cls: type[EmbeddingProvider]) -> type[EmbeddingProvider]:
        if name in _PROVIDERS:
            raise ValueError(f"Embedding provider '{name}' already registered")
        cls.name = name
        _PROVIDERS[name] = cls
        return cls

    return decorator


def get_embedding_provider(name: str, **kwargs) -> EmbeddingProvider:
    """Factory — resolve a provider by name (e.g. read from .env /
    settings). Raises ValueError on an unknown name rather than
    silently falling back — a config typo should fail loudly at
    startup, not produce embeddings from the wrong model.

    Requires src.embedding_providers to have been imported first (so
    registration has happened).
    """
    try:
        provider_cls = _PROVIDERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown embedding provider '{name}'. Available: {list(_PROVIDERS)}"
        ) from None
    return provider_cls(**kwargs)


# Per-provider default model name, used only when EMBEDDING_MODEL_NAME
# isn't set — each provider's own class default would otherwise only
# apply to sentence_transformers (whichever provider was hardcoded
# first at each call site), silently wrong for any other provider.
# 1.2.4 found EMBEDDING_MODEL_NAME being read regardless of
# EMBEDDING_PROVIDER at every call site (rag_pipeline_v0.py,
# vector_db_comparison.py, reset_vector_db.py) — a leftover
# OLLAMA_EMBEDDING_MODEL var was declared in .env.example but never
# actually consumed anywhere. Centralizing here instead of fixing each
# call site separately, so it can't drift out of sync again.
_DEFAULT_MODEL_NAMES = {
    "sentence_transformers": "all-MiniLM-L6-v2",
    "ollama": "nomic-embed-text",
}


def get_embedding_provider_from_env() -> EmbeddingProvider:
    """Resolve the embedding provider from EMBEDDING_PROVIDER/
    EMBEDDING_MODEL_NAME env vars, with a correct per-provider default
    model name if EMBEDDING_MODEL_NAME isn't set. Single source of
    truth for this resolution — every entry point should call this
    rather than reading the env vars directly, so the default-model
    logic only exists once."""
    provider_name = os.environ.get("EMBEDDING_PROVIDER", "sentence_transformers")
    model_name = os.environ.get("EMBEDDING_MODEL_NAME", _DEFAULT_MODEL_NAMES.get(provider_name, ""))
    return get_embedding_provider(provider_name, model_name=model_name)
