"""Tests for src/document_loader.py."""

import numpy as np
import pytest
from langchain_core.documents import Document

from src.document_loader import chunk_documents, load_documents


@pytest.fixture
def sample_docs(tmp_path):
    """Create a temporary directory with known .md content."""
    (tmp_path / "doc1.md").write_text("A" * 2000)  # long, forces multiple chunks
    (tmp_path / "doc2.md").write_text("Short content.")  # fits in one chunk
    (tmp_path / "empty.md").write_text("")  # should be skipped
    (tmp_path / "ignored.txt").write_text("Not matched by *.md glob")
    return tmp_path


def test_load_documents_skips_empty_and_unmatched(sample_docs):
    docs = load_documents(str(sample_docs))
    # doc1.md + doc2.md load; empty.md skipped (blank content);
    # ignored.txt skipped (glob mismatch)
    assert len(docs) == 2


def test_load_documents_empty_dir_returns_empty_list(tmp_path):
    docs = load_documents(str(tmp_path))
    assert docs == []


def test_chunk_documents_respects_max_size():
    docs = [Document(page_content="A" * 2000)]
    chunks = chunk_documents(docs, chunk_size=500, chunk_overlap=50)
    assert len(chunks) > 1
    assert all(len(c.page_content) <= 500 for c in chunks)


def test_chunk_documents_overlap_behaves():
    docs = [Document(page_content="A" * 1000)]
    chunks = chunk_documents(docs, chunk_size=300, chunk_overlap=100)
    # with overlap, consecutive chunks should share content at the boundary
    assert chunks[0].page_content[-100:] == chunks[1].page_content[:100]


def test_chunk_documents_short_content_single_chunk():
    docs = [Document(page_content="Short content.")]
    chunks = chunk_documents(docs, chunk_size=500, chunk_overlap=50)
    assert len(chunks) == 1


def test_embed_chunks_shape(monkeypatch):
    from src import document_loader

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(document_loader, "get_embedding_model", lambda: FakeModel())

    docs = [Document(page_content="a"), Document(page_content="b")]
    count, shape = document_loader.embed_chunks(docs)
    assert count == 2
    assert shape == (2, 384)
