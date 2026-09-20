"""Tests for eai/document_loaders.py.

As of 1.3.4: load_documents() dispatches every file through its
registered format loader (PDF/DOCX/Markdown/TXT), not a single-format
glob — this file's fixture reflects that. Chunking and embedding
remain out of scope here; see test_chunking.py / test_embeddings.py.
"""

import pytest

import eai.document_loaders
from eai.document_loaders import load_documents


@pytest.fixture
def sample_docs(tmp_path):
    """Create a temporary directory with known multi-format content."""
    (tmp_path / "doc1.md").write_text("A" * 2000)  # long content, still one Document
    (tmp_path / "doc2.md").write_text("Short content.")
    (tmp_path / "empty.md").write_text("")  # should be skipped (empty)
    (tmp_path / "doc3.txt").write_text("Plain text content.")  # supported as of 1.3.4
    (tmp_path / "ignored.xyz").write_text("Not matched by any registered loader")
    return tmp_path


def test_load_documents_skips_empty_and_unmatched(sample_docs):
    docs, result = load_documents(str(sample_docs))
    # doc1.md + doc2.md + doc3.txt load; empty.md skipped (blank content);
    # ignored.xyz skipped (no loader registered for .xyz)
    assert len(docs) == 3
    assert len(result.skipped_unsupported) == 1
    assert result.skipped_unsupported[0].name == "ignored.xyz"


def test_load_documents_empty_dir_returns_empty_list(tmp_path):
    docs, result = eai.document_loaders.load_documents(str(tmp_path))
    assert docs == []
