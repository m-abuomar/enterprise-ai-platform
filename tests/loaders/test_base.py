"""Tests for src/eai/loaders/base.py: dispatch by extension and single-file loading."""

from pathlib import Path

import pytest

from eai.loaders.base import (
    UnsupportedFileTypeError,
    get_loader_for_path,
    get_supported_extensions,
    load_document,
)
from eai.loaders.formats.docx import DocxLoader
from eai.loaders.formats.markdown import MarkdownLoader
from eai.loaders.formats.pdf import PdfLoader
from eai.loaders.formats.text import TextFileLoader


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


def test_load_document_uses_the_loader_for_the_extension(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("real content")

    assert [d.content for d in load_document(path)] == ["real content"]


def test_load_document_raises_for_an_unsupported_extension(tmp_path):
    with pytest.raises(UnsupportedFileTypeError, match=".zip"):
        load_document(tmp_path / "data.zip")
