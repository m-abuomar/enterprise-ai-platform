"""Tests for src/eai/chunking/chunk.py: the Chunk model and its IDs."""

from dataclasses import FrozenInstanceError

import pytest

from eai.chunking.chunk import Chunk, make_chunk_id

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


def test_chunk_is_immutable():
    chunk = Chunk(id="a.md::1", text="text", source_id="a.md", chunk_index=0)

    with pytest.raises(FrozenInstanceError):
        chunk.text = "mutated"


def test_from_text_makes_the_id_from_the_source_and_text():
    chunk = Chunk.from_text("some content", "notes/foo.md", 2, {"doc_type": "meta"})

    assert chunk == Chunk(
        id=make_chunk_id("notes/foo.md", "some content"),
        text="some content",
        source_id="notes/foo.md",
        chunk_index=2,
        metadata={"doc_type": "meta"},
    )


def test_from_text_defaults_to_the_first_chunk_with_no_metadata():
    chunk = Chunk.from_text("some content", "a.md")

    assert chunk.chunk_index == 0
    assert chunk.metadata == {}


def test_from_text_adds_the_doc_type_to_a_copy_of_the_metadata():
    metadata = {"source": "a.md"}

    chunk = Chunk.from_text("some content", "a.md", metadata=metadata, doc_type="meta")

    assert chunk.metadata == {"source": "a.md", "doc_type": "meta"}
    assert metadata == {"source": "a.md"}


def test_from_stored_takes_source_and_index_out_of_a_copy_of_the_metadata():
    metadata = {"source": "a.md", "chunk_index": 2, "doc_type": "meta"}

    chunk = Chunk.from_stored("stored-id", "text", metadata)

    assert chunk == Chunk("stored-id", "text", "a.md", 2, {"doc_type": "meta"})
    assert metadata == {"source": "a.md", "chunk_index": 2, "doc_type": "meta"}


def test_from_stored_without_metadata_uses_the_defaults():
    assert Chunk.from_stored("stored-id", "text", None) == Chunk("stored-id", "text", "", 0, {})
