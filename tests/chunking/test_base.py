"""Behaviour shared by the chunking strategies: src/eai/chunking/base.py."""

import pytest

from eai.chunking.base import (
    get_chunking_strategy,
    get_chunking_strategy_from_config,
    validate_chunk_size_overlap,
)
from eai.chunking.chunk import Chunk, make_chunk_id
from eai.chunking.strategies.recursive import RecursiveChunking
from eai.loaders.document import LoadedDocument
from eai.settings import AppConfig, ChunkingConfig

# --- validate_chunk_size_overlap ---


def test_validate_chunk_size_overlap_raises_when_overlap_equals_size():
    with pytest.raises(ValueError, match="must be smaller than"):
        validate_chunk_size_overlap(chunk_size=500, chunk_overlap=500)


def test_validate_chunk_size_overlap_raises_when_overlap_exceeds_size():
    with pytest.raises(ValueError, match="must be smaller than"):
        validate_chunk_size_overlap(chunk_size=500, chunk_overlap=600)


def test_validate_chunk_size_overlap_passes_when_overlap_smaller():
    validate_chunk_size_overlap(chunk_size=500, chunk_overlap=50)  # no raise


# --- ChunkingStrategy.chunk() — empty/whitespace handling ---


def test_chunk_empty_text_returns_empty_list():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    assert strategy.chunk("", source_id="a.md") == []


def test_chunk_whitespace_only_text_returns_empty_list():
    strategy = RecursiveChunking(chunk_size=500, chunk_overlap=50)
    assert strategy.chunk("   \n\n  \t  ", source_id="a.md") == []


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


def test_get_chunking_strategy_unknown_name_raises():
    with pytest.raises(ValueError, match="Unknown chunking strategy"):
        get_chunking_strategy("nonexistent_strategy")


def test_get_chunking_strategy_from_config_passes_the_size_and_overlap():
    config = AppConfig(chunking=ChunkingConfig(chunk_size=300, chunk_overlap=30))

    strategy = get_chunking_strategy_from_config(config)

    assert (strategy.name, strategy.chunk_size, strategy.chunk_overlap) == ("recursive", 300, 30)


def test_get_chunking_strategy_from_config_unknown_name_raises():
    config = AppConfig(chunking=ChunkingConfig(strategy="nonexistent"))

    with pytest.raises(ValueError, match="Unknown chunking strategy"):
        get_chunking_strategy_from_config(config)


def test_chunk_documents_chunks_each_document_under_its_source():
    strategy = RecursiveChunking()
    documents = [LoadedDocument("one", {"source": "a.md"}), LoadedDocument("two", {})]

    chunks = strategy.chunk_documents(documents)

    assert [(c.source_id, c.text, c.chunk_index) for c in chunks] == [
        ("a.md", "one", 0),
        ("unknown", "two", 0),
    ]
