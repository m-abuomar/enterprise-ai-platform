"""Tests for src/eai/chunking/strategies/recursive.py."""

import pytest

from eai.chunking.base import (
    get_chunking_strategy,
)
from eai.chunking.strategies.recursive import RecursiveChunking


def test_recursive_chunking_raises_via_base_init():
    """Confirms the shared validation actually runs through
    ChunkingStrategy's base __init__ (super().__init__ call), not just
    that the standalone function works in isolation."""
    with pytest.raises(ValueError, match="must be smaller than"):
        RecursiveChunking(chunk_size=100, chunk_overlap=100)


# --- RecursiveChunking behavior (relocated from test_document_loader.py) ---


def test_recursive_chunking_respects_max_size():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    chunks = strategy.chunk("A" * 2000, source_id="a.md")
    assert len(chunks) > 1
    assert all(len(c.text) <= 500 for c in chunks)


def test_recursive_chunking_overlap_behaves():
    strategy = RecursiveChunking(chunk_size=300, chunk_overlap=100)
    chunks = strategy.chunk("A" * 1000, source_id="a.md")
    # with overlap, consecutive chunks should share content at the boundary
    assert chunks[0].text[-100:] == chunks[1].text[:100]


def test_recursive_chunking_short_content_single_chunk():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    chunks = strategy.chunk("Short content.", source_id="a.md")
    assert len(chunks) == 1


# --- Registry ---


def test_get_chunking_strategy_returns_recursive_by_default_name():
    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    assert isinstance(strategy, RecursiveChunking)
    assert strategy.name == "recursive"
