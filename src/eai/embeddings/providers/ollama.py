"""
Comparison/experimentation provider: Ollama's nomic-embed-text (768-dim).

NOT compatible with existing Chroma/Qdrant/pgvector collections
(indexed at 384-dim via sentence_transformers) without a full re-index.
See notes/embeddings-chunking-overview.md, "Dimensionality mismatch"
(flagged in 1.2.2).

Uses an explicit host, not the ollama package's default client. Reads
OLLAMA_HOST from config rather than hardcoding an override, so it
works correctly both inside the Dev Container (host.docker.internal)
and on the host (127.0.0.1) — see the 1.2.2 kernel/localhost gotcha in
notes/embeddings-chunking-overview.md for background on why an
explicit host matters here at all.

As of 1.2.4: uses Ollama's /api/embed endpoint (client.embed(), plural
"embeddings" in the response), which genuinely accepts a batch of
inputs in one request. 1.2.2/1.2.3 used /api/embeddings
(client.embeddings(), singular), which only takes one prompt per call —
embed() previously looped over that endpoint, one call per text, which
was documented honestly as fake batching rather than claimed as real.
That workaround is no longer needed.
"""

from __future__ import annotations

import ollama

from eai.embeddings.base import EMBEDDING_PROVIDERS, EmbeddingProvider
from eai.settings import DEFAULT_MODEL_TIMEOUT, DeploymentSettings

# nomic-embed-text's known output size — confirmed in 1.2.2 via both
# a live API call and Ollama's own /api/tags metadata
_NOMIC_EMBED_TEXT_DIMENSION = 768
# Texts per request, so the timeout applies to a small batch and not to a whole corpus.
_BATCH_SIZE = 64


@EMBEDDING_PROVIDERS.register("ollama")
class OllamaEmbeddings(EmbeddingProvider):
    def __init__(
        self,
        model_name: str = "nomic-embed-text",
        host: str | None = None,
        timeout: float = DEFAULT_MODEL_TIMEOUT,
    ):
        self.model_name = model_name
        resolved_host = host or DeploymentSettings().ollama_host
        self._client = ollama.Client(host=resolved_host, timeout=timeout)
        self._dimension = (
            _NOMIC_EMBED_TEXT_DIMENSION
            if model_name == "nomic-embed-text"
            else self._probe_dimension()
        )

    def _probe_dimension(self) -> int:
        """Fallback for any Ollama embedding model other than
        nomic-embed-text — embed a throwaway string once to learn its
        output size, rather than hardcoding a table of every model."""
        sample = self._client.embed(model=self.model_name, input="probe")
        return len(sample["embeddings"][0])

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One /api/embed request per _BATCH_SIZE texts — genuinely batched, not a
        loop over the single-prompt /api/embeddings endpoint (see
        module docstring for the 1.2.4 change from the earlier
        loop-based version).

        Fail-fast on error (1.2.4): a timeout/connection/API error
        from Ollama is re-raised with context (provider, batch size)
        rather than silently dropping the batch or returning partial
        results — for this project's small, controllable corpus, a
        loud failure that names what happened is more useful than
        skip-and-log, which would need the caller to separately notice
        something got silently skipped.
        """
        embeddings: list[list[float]] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = texts[start : start + _BATCH_SIZE]
            try:
                response = self._client.embed(model=self.model_name, input=batch)
            except Exception as e:
                raise RuntimeError(
                    f"Ollama embedding call failed (model={self.model_name!r}, "
                    f"batch_size={len(batch)}): {e}"
                ) from e
            embeddings.extend(response["embeddings"])
        return embeddings
