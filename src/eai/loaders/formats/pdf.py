from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader

from eai.loaders.base import DocumentLoader, register_loader
from eai.loaders.document import LoadedDocument


@register_loader
class PdfLoader(DocumentLoader):
    extensions = (".pdf",)

    def load(self, file_path: Path) -> list[LoadedDocument]:
        docs = PyPDFLoader(str(file_path)).load()
        return [LoadedDocument(content=d.page_content, metadata=d.metadata) for d in docs]
