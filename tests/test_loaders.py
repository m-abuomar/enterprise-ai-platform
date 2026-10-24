"""Unit tests for eai/loaders/formats/*.py — each loader plugin in isolation,
mocked against the underlying langchain loader class so these run fast
and don't need real PDF/DOCX parsing libraries to succeed/fail
correctly. Live, real-file exercise of these loaders happens in
test_document_loader.py (via load_documents()) and
test_ingestion_e2e.py, not here.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from eai.loaders.base import get_loader_for_path, get_supported_extensions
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


@patch("eai.loaders.formats.pdf.PyPDFLoader")
def test_pdf_loader_maps_page_content_and_metadata(mock_pypdf_loader):
    fake_doc = MagicMock(page_content="page text", metadata={"page": 0, "source": "x.pdf"})
    mock_pypdf_loader.return_value.load.return_value = [fake_doc]

    docs = PdfLoader().load(Path("x.pdf"))

    assert len(docs) == 1
    assert docs[0].content == "page text"
    assert docs[0].metadata == {"page": 0, "source": "x.pdf"}
    mock_pypdf_loader.assert_called_once_with("x.pdf")


@patch("eai.loaders.formats.docx.Docx2txtLoader")
def test_docx_loader_maps_page_content_and_metadata(mock_docx_loader):
    fake_doc = MagicMock(page_content="docx text", metadata={"source": "x.docx"})
    mock_docx_loader.return_value.load.return_value = [fake_doc]

    docs = DocxLoader().load(Path("x.docx"))

    assert len(docs) == 1
    assert docs[0].content == "docx text"
    mock_docx_loader.assert_called_once_with("x.docx")


@patch("eai.loaders.formats.markdown.UnstructuredMarkdownLoader")
def test_markdown_loader_uses_single_mode(mock_md_loader):
    fake_doc = MagicMock(page_content="md text", metadata={"source": "x.md"})
    mock_md_loader.return_value.load.return_value = [fake_doc]

    docs = MarkdownLoader().load(Path("x.md"))

    assert len(docs) == 1
    assert docs[0].content == "md text"
    mock_md_loader.assert_called_once_with("x.md", mode="single")


@patch("eai.loaders.formats.text.TextLoader")
def test_text_loader_maps_page_content_and_metadata(mock_text_loader):
    fake_doc = MagicMock(page_content="plain text", metadata={"source": "x.txt"})
    mock_text_loader.return_value.load.return_value = [fake_doc]

    docs = TextFileLoader().load(Path("x.txt"))

    assert len(docs) == 1
    assert docs[0].content == "plain text"
