from pathlib import Path

from langchain_community.document_loaders import TextLoader

from eai.document_loaders import DocumentLoader, LoadedDocument, register_loader


@register_loader
class TextFileLoader(DocumentLoader):
    extensions = (".txt",)

    def load(self, file_path: Path) -> list[LoadedDocument]:
        docs = TextLoader(str(file_path)).load()
        return [LoadedDocument(content=d.page_content, metadata=d.metadata) for d in docs]
