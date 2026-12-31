from pathlib import Path

from langchain_community.document_loaders import UnstructuredMarkdownLoader

from eai.loaders.base import DocumentLoader, register_loader
from eai.loaders.document import LoadedDocument


@register_loader
class MarkdownLoader(DocumentLoader):
    extensions = (".md",)

    def load(self, file_path: Path) -> list[LoadedDocument]:
        # mode="single" per the 1.3.1 decision — "elements" mode was evaluated
        # in 1.3.2 as a structure-aware alternative but deliberately not adopted.
        docs = UnstructuredMarkdownLoader(str(file_path), mode="single").load()
        return [LoadedDocument(content=d.page_content, metadata=d.metadata) for d in docs]
