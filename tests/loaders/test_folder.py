"""Tests for src/eai/loaders/folder.py: load_documents() on real files."""

import pytest

from eai.loaders.folder import load_documents
from tests.support.paths import FIXTURES_DIR


@pytest.fixture
def sample_docs(tmp_path):
    """Create a temporary directory with known .md content."""
    (tmp_path / "doc1.md").write_text("A" * 2000)  # long content, still one Document
    (tmp_path / "doc2.md").write_text("Short content.")
    (tmp_path / "empty.md").write_text("")  # should be skipped
    (tmp_path / "doc3.txt").write_text("Another supported format")
    return tmp_path


def test_load_documents_skips_empty_files(sample_docs):
    docs, result = load_documents(str(sample_docs))

    assert sorted(d.metadata["source"] for d in docs) == ["doc1.md", "doc2.md", "doc3.txt"]
    assert result.errored == []


def test_load_documents_empty_dir_returns_empty_list(tmp_path):
    docs, result = load_documents(str(tmp_path))
    assert docs == []


def test_load_documents_reports_unsupported_extension(tmp_path):
    (tmp_path / "readme.md").write_text("content")
    (tmp_path / "data.zip").write_bytes(b"not a real zip, just bytes")

    docs, result = load_documents(str(tmp_path))

    assert len(docs) == 1
    assert len(result.skipped_unsupported) == 1
    assert result.skipped_unsupported[0].name == "data.zip"
    assert len(result.errored) == 0


def test_load_documents_isolates_per_file_errors(tmp_path):
    """A corrupted file of a SUPPORTED extension should be caught and
    reported, not crash the whole batch. Uses the shared corrupted.pdf
    fixture (tests/fixtures/generate_sample_docs.py) rather than
    inline bytes, so this stays reproducible alongside the other
    fixtures."""
    import shutil

    (tmp_path / "good.md").write_text("real content")
    shutil.copy(FIXTURES_DIR / "sample_docs" / "corrupted.pdf", tmp_path / "corrupted.pdf")

    docs, result = load_documents(str(tmp_path))

    assert len(docs) == 1  # only good.md loaded
    assert docs[0].content == "real content"
    assert len(result.errored) == 1
    assert result.errored[0][0].name == "corrupted.pdf"
    assert isinstance(result.errored[0][1], Exception)


def test_load_documents_normalizes_source_to_filename_regardless_of_path_form(tmp_path):
    """Regression test for the 1.3.4 orphan-cleanup bug: source metadata
    must be stable across relative vs absolute source_dir invocations,
    or get_all_known_sources()-based orphan detection produces false
    positives (see notes/rag-v1-ingestion-overview.md, 1.3.4 section)."""
    (tmp_path / "doc.md").write_text("content")

    docs_relative, _ = load_documents(str(tmp_path))
    docs_absolute, _ = load_documents(str(tmp_path.resolve()))

    assert docs_relative[0].metadata["source"] == "doc.md"
    assert docs_absolute[0].metadata["source"] == "doc.md"
    assert docs_relative[0].metadata["source"] == docs_absolute[0].metadata["source"]


def test_load_documents_all_four_formats(tmp_path):
    """Uses the same fixture-generation approach as
    tests/fixtures/generate_sample_docs.py, scoped to this test's own
    tmp_path rather than the shared fixture directory."""
    import shutil

    fixture_dir = FIXTURES_DIR / "sample_docs"
    for filename in ["architecture.pdf", "design-notes.docx", "readme-sample.md", "existing.txt"]:
        shutil.copy(fixture_dir / filename, tmp_path / filename)

    docs, result = load_documents(str(tmp_path))

    assert len(result.loaded) == 4
    assert len(result.skipped_unsupported) == 0
    assert len(result.errored) == 0
    assert len(docs) >= 4  # PDF contributes 2 (one per page), so >= not ==
