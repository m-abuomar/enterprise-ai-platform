"""
Production default: sentence-transformers/all-MiniLM-L6-v2 (384-dim).
Matches existing Chroma/Qdrant/pgvector collections from Story 1.1 —
this is the provider get_embedding_provider() resolves to unless
config.yml's embedding.provider explicitly overrides it.
"""

from __future__ import annotations

from sentence_transformers import SentenceTransformer

from eai.embeddings.base import (
    DEFAULT_SENTENCE_TRANSFORMERS_MODEL,
    EMBEDDING_PROVIDERS,
    EmbeddingProvider,
)


@EMBEDDING_PROVIDERS.register("sentence_transformers")
class SentenceTransformerEmbeddings(EmbeddingProvider):
    uses_hf_cache = True

    def __init__(self, model_name: str = DEFAULT_SENTENCE_TRANSFORMERS_MODEL):
        self.model_name = model_name
        # Explicit instance attribute, constructed here — NOT a lazy
        # module-level global like document_loader.py's old
        # get_embedding_model(). One instance per provider object,
        # its lifetime is whatever the caller decides.
        self._model = SentenceTransformer(model_name)
        self._dimension = self._model.get_embedding_dimension()

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """encode() already batches internally — no per-text loop needed.

        Fail-fast on error (1.2.4): wraps any encode() failure with
        context (model, batch size) rather than letting an opaque
        library exception surface — same reasoning as the ollama
        provider's embed()."""
        try:
            return self._model.encode(texts).tolist()
        except Exception as e:
            raise RuntimeError(
                f"sentence_transformers embedding call failed "
                f"(model={self.model_name!r}, batch_size={len(texts)}): {e}"
            ) from e
