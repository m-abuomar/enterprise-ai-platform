"""Tests for src/eai/loaders/formats/pdf.py, with the langchain loader mocked."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from eai.loaders.formats.pdf import PdfLoader


@patch("eai.loaders.formats.pdf.PyPDFLoader")
def test_pdf_loader_maps_page_content_and_metadata(mock_pypdf_loader):
    fake_doc = MagicMock(page_content="page text", metadata={"page": 0, "source": "x.pdf"})
    mock_pypdf_loader.return_value.load.return_value = [fake_doc]

    docs = PdfLoader().load(Path("x.pdf"))

    assert len(docs) == 1
    assert docs[0].content == "page text"
    assert docs[0].metadata == {"page": 0, "source": "x.pdf"}
    mock_pypdf_loader.assert_called_once_with("x.pdf")
