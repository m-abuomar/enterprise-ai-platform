"""
Structure-aware chunking — the default strategy.

See notes/embeddings-chunking-overview.md (1.2.2 findings):
CharacterTextSplitter hit a "chunk longer than specified" warning on
real content because it has no fallback when its configured separator
isn't present in a paragraph. RecursiveCharacterTextSplitter falls
back through paragraph -> sentence -> word separators instead, which
is why it's the default here rather than a plain character splitter.
"""

from __future__ import annotations

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.chunking import ChunkingStrategy, register_strategy


@register_strategy("recursive")
class RecursiveChunking(ChunkingStrategy):
    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )

    def split(self, text: str) -> list[str]:
        return self._splitter.split_text(text)
