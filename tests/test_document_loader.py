"""Tests for src/document_loader.py.

As of 1.2.3, this module only loads raw documents from disk — chunking
and embedding moved to src/chunking.py and src/embeddings.py
respectively. Tests for those live in test_chunking.py and
test_embeddings.py, not here; this file's scope shrank to match
document_loader.py's actual current scope.
"""

import pytest

from eai.document_loaders import load_documents


@pytest.fixture
def sample_docs(tmp_path):
    """Create a temporary directory with known .md content."""
    (tmp_path / "doc1.md").write_text("A" * 2000)  # long content, still one Document
    (tmp_path / "doc2.md").write_text("Short content.")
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
