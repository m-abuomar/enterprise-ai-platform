"""
Embeddings core: the EmbeddingProvider interface and a self-registering
provider registry — same pattern as src/eai/chunking/base.py, for consistency.

Two providers exist (see src/eai/embeddings/providers/):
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

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, ClassVar

from eai.registry import Registry

if TYPE_CHECKING:
    from eai.settings import AppConfig

# Here and not in the provider module, so the cache check can read it without importing the
# model library.
DEFAULT_SENTENCE_TRANSFORMERS_MODEL = "all-MiniLM-L6-v2"


class EmbeddingProvider(ABC):
    """Common interface every embedding provider implements."""

    name: str
    # True when the model comes from the Hugging Face cache (HF_HOME): `make hf-cache-fill`
    # and `make deploy-cache-fill` download it. Providers that call a server leave it False.
    uses_hf_cache: ClassVar[bool] = False

    @classmethod
    def from_config(cls, config: AppConfig) -> EmbeddingProvider:
        """Build the provider from config.yml. With no embedding.model_name, the provider's
        own default model applies."""
        model_name = config.embedding.model_name
        return cls(model_name=model_name) if model_name else cls()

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


# Filled on the first lookup, which imports the plugin modules (see eai.registry). Each one
# is decorated with @EMBEDDING_PROVIDERS.register("<name>"). A duplicate name raises ValueError.
EMBEDDING_PROVIDERS: Registry[type[EmbeddingProvider]] = Registry(
    "embedding provider", set_name=True, plugins="eai.embeddings.providers"
)


def get_embedding_provider(name: str, **kwargs) -> EmbeddingProvider:
    """Factory — resolve a provider by name (e.g. read from .env /
    settings). Raises ValueError on an unknown name rather than
    silently falling back — a config typo should fail loudly at
    startup, not produce embeddings from the wrong model.

    Requires eai.embeddings.providers to have been imported first (so
    registration has happened).
    """
    return EMBEDDING_PROVIDERS.create(name, **kwargs)


def get_embedding_provider_from_config(config: AppConfig) -> EmbeddingProvider:
    """The provider that config.yml names, built by its from_config().

    `config` is required (since 2.5.7), so this function never reads config.yml itself and
    stays testable without a config.yml on disk.
    """
    return EMBEDDING_PROVIDERS.require(config.embedding.provider).from_config(config)
