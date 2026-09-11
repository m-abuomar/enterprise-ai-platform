"""
Comparison/experimentation provider: Ollama's nomic-embed-text (768-dim).

NOT compatible with existing Chroma/Qdrant/pgvector collections
(indexed at 384-dim via sentence_transformers) without a full re-index.
See notes/embeddings-chunking-overview.md, "Dimensionality mismatch"
(flagged in 1.2.2).

Uses an explicit host, not the ollama package's default client, per
the 1.2.2 gotcha: a Jupyter kernel running outside the Dev Container
failed to resolve `localhost` for Ollama's API even though curl/CLI
worked fine from the same terminal. Inside the Dev Container (the
project's actual runtime), OLLAMA_HOST=host.docker.internal resolves
correctly — this provider reads that from config rather than
hardcoding an override, so it works correctly in both contexts.
"""

from __future__ import annotations

import ollama

from src.embeddings import EmbeddingProvider, register_provider

# nomic-embed-text's known output size — confirmed in 1.2.2 via both
# a live API call and Ollama's own /api/tags metadata
_NOMIC_EMBED_TEXT_DIMENSION = 768


@register_provider("ollama")
class OllamaEmbeddings(EmbeddingProvider):
    def __init__(
        self,
        model_name: str = "nomic-embed-text",
        host: str = "http://localhost:11434",
    ):
        self.model_name = model_name
        self._client = ollama.Client(host=host)
        self._dimension = (
            _NOMIC_EMBED_TEXT_DIMENSION
            if model_name == "nomic-embed-text"
            else self._probe_dimension()
        )

    def _probe_dimension(self) -> int:
        """Fallback for any Ollama embedding model other than
        nomic-embed-text — embed a throwaway string once to learn its
        output size, rather than hardcoding a table of every model."""
        sample = self._client.embeddings(model=self.model_name, prompt="probe")
        return len(sample["embedding"])

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Ollama's /api/embeddings takes one prompt per call — no
        # native batch endpoint as of the version tested in 1.2.2, so
        # batching here means "loop with one shared client", not a
        # single batched request. 1.2.4 revisits whether a newer
        # Ollama version adds real batch support.
        return [
            self._client.embeddings(model=self.model_name, prompt=text)["embedding"]
            for text in texts
        ]
