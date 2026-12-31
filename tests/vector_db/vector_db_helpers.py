"""Fakes shared by the tests of this folder."""

from eai.chunking.chunk import Chunk
from eai.embeddings.base import EmbeddingProvider


class FakeEmbedder(EmbeddingProvider):
    """Minimal stand-in — fixed 3-dim output, no real model loading."""

    name = "fake"

    @property
    def dimension(self) -> int:
        return 3

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]


def make_chunks() -> list[Chunk]:
    return [
        Chunk(id="src.md::aaa1", text="hello", source_id="src.md", chunk_index=0, metadata={}),
        Chunk(id="src.md::bbb2", text="world", source_id="src.md", chunk_index=1, metadata={}),
    ]
