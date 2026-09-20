from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader

from eai.document_loaders import DocumentLoader, LoadedDocument, register_loader


@register_loader
class PdfLoader(DocumentLoader):
    extensions = (".pdf",)

    def load(self, file_path: Path) -> list[LoadedDocument]:
        docs = PyPDFLoader(str(file_path)).load()
        return [LoadedDocument(content=d.page_content, metadata=d.metadata) for d in docs]
