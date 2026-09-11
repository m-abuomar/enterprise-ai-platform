"""
Token-count-based chunking (tiktoken under the hood) — more accurate
than raw character counts for LLM context-window budgeting.
"""

from __future__ import annotations

from langchain_text_splitters import TokenTextSplitter

from src.chunking import ChunkingStrategy, register_strategy


@register_strategy("token")
class TokenChunking(ChunkingStrategy):
    def __init__(self, chunk_size: int = 200, chunk_overlap: int = 20):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._splitter = TokenTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    def split(self, text: str) -> list[str]:
        return self._splitter.split_text(text)
