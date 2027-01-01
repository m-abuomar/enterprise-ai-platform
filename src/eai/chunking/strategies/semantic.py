import warnings

from langchain_core.embeddings import Embeddings

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message="`langchain-experimental` is being sunset",
        category=DeprecationWarning,
    )
    from langchain_experimental.text_splitter import SemanticChunker

from eai.chunking.base import CHUNKING_STRATEGIES, ChunkingStrategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig


class _EmbedderAdapter(Embeddings):
    """Adapts the project's embedder to LangChain's Embeddings interface,
    so SemanticChunker uses the same embedding provider as the rest
    of the pipeline rather than pulling in a separate model.
    """

    def __init__(self, embedder):
        self.embedder = embedder

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embedder.embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.embedder.embed_one(text)


@CHUNKING_STRATEGIES.register("semantic")
class SemanticChunkingStrategy(ChunkingStrategy):
    """Splits text where embedding similarity between consecutive
    sentences drops, using LangChain's SemanticChunker under the hood.

    Doesn't use chunk_size/chunk_overlap, so this constructor doesn't
    call super().__init__(chunk_size, chunk_overlap) — consistent with
    ChunkingStrategy's own docstring on strategies that don't need them.
    """

    def __init__(
        self,
        embedder,
        breakpoint_threshold_type: str = "percentile",
        breakpoint_threshold_amount: float | None = None,
    ):
        self.embedder = embedder
        kwargs = {"breakpoint_threshold_type": breakpoint_threshold_type}
        if breakpoint_threshold_amount is not None:
            kwargs["breakpoint_threshold_amount"] = breakpoint_threshold_amount
        self._splitter = SemanticChunker(_EmbedderAdapter(embedder), **kwargs)

    @classmethod
    def from_config(cls, config: AppConfig) -> "SemanticChunkingStrategy":
        """Uses the configured embedding provider; chunk_size and chunk_overlap do not apply."""
        return cls(embedder=get_embedding_provider_from_config(config))

    def split(self, text: str) -> list[str]:
        if not text.strip():
            return []
        docs = self._splitter.create_documents([text])
        return [d.page_content for d in docs]
