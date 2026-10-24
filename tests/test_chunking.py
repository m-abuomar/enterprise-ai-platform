"""Tests for src/eai/chunking/base.py and src/eai/chunking/strategies/."""

import pytest

import eai.chunking.strategies  # noqa: F401 — registers chunking strategies
from eai.chunking.base import (
    Chunk,
    get_chunking_strategy,
    make_chunk_id,
    validate_chunk_size_overlap,
)
from eai.chunking.strategies.recursive import RecursiveChunking
from eai.chunking.strategies.token import TokenChunking

# --- make_chunk_id ---
# Replaces the old src.vector_store._chunk_id(source, index) tests —
# semantics changed from index-based to content-based, so these are
# reframed around content sensitivity rather than position.


def test_make_chunk_id_deterministic():
    """Same source + same text always produces the same ID."""
    id1 = make_chunk_id("notes/foo.md", "some content")
    id2 = make_chunk_id("notes/foo.md", "some content")
    assert id1 == id2


def test_make_chunk_id_differs_by_content():
    """Same source, different text -> different ID (content change detected)."""
    id1 = make_chunk_id("notes/foo.md", "original content")
    id2 = make_chunk_id("notes/foo.md", "edited content")
    assert id1 != id2


def test_make_chunk_id_differs_by_source():
    """Same text, different source -> different ID."""
    id1 = make_chunk_id("notes/foo.md", "same content")
    id2 = make_chunk_id("notes/bar.md", "same content")
    assert id1 != id2


def test_make_chunk_id_format():
    chunk_id = make_chunk_id("notes/foo.md", "some content")
    assert chunk_id.startswith("notes/foo.md::")
    assert len(chunk_id.split("::")[1]) == 16


# --- validate_chunk_size_overlap ---


def test_validate_chunk_size_overlap_raises_when_overlap_equals_size():
    with pytest.raises(ValueError, match="must be smaller than"):
        validate_chunk_size_overlap(chunk_size=500, chunk_overlap=500)


def test_validate_chunk_size_overlap_raises_when_overlap_exceeds_size():
    with pytest.raises(ValueError, match="must be smaller than"):
        validate_chunk_size_overlap(chunk_size=500, chunk_overlap=600)


def test_validate_chunk_size_overlap_passes_when_overlap_smaller():
    validate_chunk_size_overlap(chunk_size=500, chunk_overlap=50)  # no raise


def test_recursive_chunking_raises_via_base_init():
    """Confirms the shared validation actually runs through
    ChunkingStrategy's base __init__ (super().__init__ call), not just
    that the standalone function works in isolation."""
    with pytest.raises(ValueError, match="must be smaller than"):
        RecursiveChunking(chunk_size=100, chunk_overlap=100)


def test_token_chunking_raises_via_base_init():
    with pytest.raises(ValueError, match="must be smaller than"):
        TokenChunking(chunk_size=100, chunk_overlap=150)


# --- ChunkingStrategy.chunk() — empty/whitespace handling ---


def test_chunk_empty_text_returns_empty_list():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    assert strategy.chunk("", source_id="a.md") == []


def test_chunk_whitespace_only_text_returns_empty_list():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    assert strategy.chunk("   \n\n  \t  ", source_id="a.md") == []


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


# --- Chunk object shape ---


def test_chunk_assigns_correct_index_and_metadata():
    strategy = RecursiveChunking(chunk_size=50, chunk_overlap=10)
    chunks = strategy.chunk("A" * 200, source_id="a.md", metadata={"custom": "value"})

    assert all(isinstance(c, Chunk) for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.source_id == "a.md" for c in chunks)
    assert all(c.metadata["strategy"] == "recursive" for c in chunks)
    assert all(c.metadata["custom"] == "value" for c in chunks)


def test_chunk_id_matches_make_chunk_id():
    """Chunk.id should be exactly what make_chunk_id(source_id, text)
    would produce for that chunk's own text — no drift between the two."""
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    chunks = strategy.chunk("Short content.", source_id="a.md")
    assert chunks[0].id == make_chunk_id("a.md", chunks[0].text)


def test_chunk_is_immutable():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    chunk = strategy.chunk("Short content.", source_id="a.md")[0]
    with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
        chunk.text = "mutated"


# --- Registry ---


def test_get_chunking_strategy_returns_recursive_by_default_name():
    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    assert isinstance(strategy, RecursiveChunking)
    assert strategy.name == "recursive"


def test_get_chunking_strategy_returns_token():
    strategy = get_chunking_strategy("token", chunk_size=200, chunk_overlap=20)
    assert isinstance(strategy, TokenChunking)
    assert strategy.name == "token"


def test_get_chunking_strategy_unknown_name_raises():
    with pytest.raises(ValueError, match="Unknown chunking strategy"):
        get_chunking_strategy("nonexistent_strategy")
