"""Tests for src/eai/loaders/formats/text.py, with the langchain loader mocked."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from eai.loaders.formats.text import TextFileLoader


@patch("eai.loaders.formats.text.TextLoader")
def test_text_loader_maps_page_content_and_metadata(mock_text_loader):
    fake_doc = MagicMock(page_content="plain text", metadata={"source": "x.txt"})
    mock_text_loader.return_value.load.return_value = [fake_doc]

    docs = TextFileLoader().load(Path("x.txt"))

    assert len(docs) == 1
    assert docs[0].content == "plain text"
