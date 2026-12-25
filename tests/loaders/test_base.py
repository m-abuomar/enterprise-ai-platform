"""Tests for src/eai/loaders/base.py: dispatch by extension and load_documents() on real files."""

from pathlib import Path

import pytest

from eai.loaders.base import (
    get_loader_for_path,
    get_supported_extensions,
    infer_doc_type,
    load_documents,
)
from eai.loaders.formats.docx import DocxLoader
from eai.loaders.formats.markdown import MarkdownLoader
from eai.loaders.formats.pdf import PdfLoader
from eai.loaders.formats.text import TextFileLoader
from tests.support.paths import FIXTURES_DIR


def test_get_supported_extensions_includes_all_four():
    extensions = get_supported_extensions()
    assert {".pdf", ".docx", ".md", ".txt"}.issubset(set(extensions))


@pytest.mark.parametrize(
    "filename,expected_cls",
    [
        ("report.pdf", PdfLoader),
        ("notes.docx", DocxLoader),
        ("readme.md", MarkdownLoader),
        ("data.txt", TextFileLoader),
    ],
)
def test_get_loader_for_path_dispatches_correctly(filename, expected_cls):
    loader = get_loader_for_path(Path(filename))
    assert isinstance(loader, expected_cls)


def test_get_loader_for_path_unsupported_returns_none():
    assert get_loader_for_path(Path("archive.zip")) is None


def test_get_loader_for_path_case_insensitive():
    loader = get_loader_for_path(Path("REPORT.PDF"))
    assert isinstance(loader, PdfLoader)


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


@pytest.mark.parametrize(
    "filename,expected_doc_type",
    [
        ("oci-compute.md", "primary"),
        ("dev-environment.md", "primary"),
        ("vector-databases-overview.md", "meta"),
        ("rag-v1-ingestion-overview.md", "meta"),
        ("rag-v1-retrieval-generation-overview.md", "meta"),
        ("capstone-progress-log.md", "meta"),
        (
            "some-new-file-nobody-has-written-yet.md",
            "primary",
        ),  # confirms the default branch, not just special cases
    ],
)
def test_infer_doc_type(filename, expected_doc_type):
    assert infer_doc_type(filename) == expected_doc_type
