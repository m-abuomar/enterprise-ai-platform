"""Tests for src/eai/loaders/document.py."""

from eai.loaders.document import LoadedDocument


def test_loaded_document_keeps_content_and_metadata():
    document = LoadedDocument("text", {"source": "a.md"})

    assert document.content == "text"
    assert document.metadata == {"source": "a.md"}
