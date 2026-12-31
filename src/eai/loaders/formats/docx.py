from pathlib import Path

from langchain_community.document_loaders import Docx2txtLoader

from eai.loaders.base import DocumentLoader, register_loader
from eai.loaders.document import LoadedDocument


@register_loader
class DocxLoader(DocumentLoader):
    extensions = (".docx",)

    def load(self, file_path: Path) -> list[LoadedDocument]:
        docs = Docx2txtLoader(str(file_path)).load()
        return [LoadedDocument(content=d.page_content, metadata=d.metadata) for d in docs]
