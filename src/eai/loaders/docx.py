from pathlib import Path

from langchain_community.document_loaders import Docx2txtLoader

from eai.document_loaders import DocumentLoader, LoadedDocument, register_loader


@register_loader
class DocxLoader(DocumentLoader):
    extensions = (".docx",)

    def load(self, file_path: Path) -> list[LoadedDocument]:
        docs = Docx2txtLoader(str(file_path)).load()
        return [LoadedDocument(content=d.page_content, metadata=d.metadata) for d in docs]
