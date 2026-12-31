"""Tests for src/eai/loaders/formats/docx.py, with the langchain loader mocked."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from eai.loaders.formats.docx import DocxLoader


@patch("eai.loaders.formats.docx.Docx2txtLoader")
def test_docx_loader_maps_page_content_and_metadata(mock_docx_loader):
    fake_doc = MagicMock(page_content="docx text", metadata={"source": "x.docx"})
    mock_docx_loader.return_value.load.return_value = [fake_doc]

    docs = DocxLoader().load(Path("x.docx"))

    assert len(docs) == 1
    assert docs[0].content == "docx text"
    mock_docx_loader.assert_called_once_with("x.docx")
