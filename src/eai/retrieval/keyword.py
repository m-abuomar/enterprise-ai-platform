"""
BM25 keyword search — the sparse half of hybrid retrieval (Story 1.5).
Sized to sit alongside vector_db/base.py rather than inside it,
since it's a separate retrieval mechanism, not a DB adapter.
"""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from eai.chunking.chunk import Chunk


def tokenize(text: str) -> list[str]:
    """Tokenizer for BM25 indexing and querying.

    Also emits bare shape-code substrings (e.g. "e2.1.micro") even when
    embedded inside a longer dotted string like "vm.standard.e2.1.micro" —
    found+fixed in 1.5.2's lab: the plain regex alone treats the whole
    dotted string as one token, so a query naming just the shape code
    (E2.1.Micro) never matches text using the full VM.Standard.* form.
    """
    s = text.lower()
    tokens = [t.strip(".") for t in re.findall(r"[a-z0-9.]+", s) if t.strip(".")]
    shape_codes = re.findall(r"\b[a-z]\d+(?:\.\w+)+\b", s)
    return tokens + shape_codes


class KeywordSearchIndex:
    """Wraps BM25Okapi with the project's Chunk objects, so callers
    work with chunk.id, not raw array indices."""

    def __init__(self, chunks: list[Chunk]):
        if not chunks:
            raise ValueError(
                "KeywordSearchIndex requires at least one chunk — got an empty "
                "chunk universe (check that the corpus has been ingested and "
                "doc_type filtering isn't excluding everything)"
            )
        self._chunks = chunks
        self._bm25 = BM25Okapi([tokenize(c.text) for c in chunks])

    def rank(self, query: str, n: int = 10) -> list[str]:
        """Returns chunk.id strings, best match first."""
        scores = self._bm25.get_scores(tokenize(query))
        order = sorted(range(len(self._chunks)), key=lambda i: scores[i], reverse=True)
        return [self._chunks[i].id for i in order[:n]]
