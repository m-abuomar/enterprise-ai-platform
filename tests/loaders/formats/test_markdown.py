"""Tests for src/eai/loaders/formats/markdown.py, with the langchain loader mocked."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from eai.loaders.formats.markdown import MarkdownLoader


@patch("eai.loaders.formats.markdown.UnstructuredMarkdownLoader")
def test_markdown_loader_uses_single_mode(mock_md_loader):
    fake_doc = MagicMock(page_content="md text", metadata={"source": "x.md"})
    mock_md_loader.return_value.load.return_value = [fake_doc]

    docs = MarkdownLoader().load(Path("x.md"))

    assert len(docs) == 1
    assert docs[0].content == "md text"
    mock_md_loader.assert_called_once_with("x.md", mode="single")
