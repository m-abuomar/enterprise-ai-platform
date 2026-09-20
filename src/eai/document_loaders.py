import os
from abc import ABC, abstractmethod
from pathlib import Path


class LoadedDocument:
    """Common shape every loader plugin returns — mirrors langchain's Document
    (page_content + metadata) so downstream chunking code doesn't care which
    loader produced it."""

    def __init__(self, content: str, metadata: dict):
        self.content = content
        self.metadata = metadata


class DocumentLoader(ABC):
    """Base class every format-specific loader plugin implements."""

    extensions: tuple[str, ...] = ()  # e.g. (".pdf",) — set by subclasses

    @abstractmethod
    def load(self, file_path: Path) -> list[LoadedDocument]: ...


_LOADER_REGISTRY: dict[str, DocumentLoader] = {}


def register_loader(cls):
    """Decorator: instantiates the loader and registers it against its
    declared extensions. Adding a new format = new file + this decorator,
    never editing this module."""
    instance = cls()
    for ext in instance.extensions:
        _LOADER_REGISTRY[ext.lower()] = instance
    return cls


def get_loader_for_path(file_path: Path) -> DocumentLoader | None:
    return _LOADER_REGISTRY.get(file_path.suffix.lower())


def get_supported_extensions() -> tuple[str, ...]:
    return tuple(_LOADER_REGISTRY.keys())


class UnsupportedFileTypeError(Exception):
    """Raised when no loader is registered for a file's extension."""


def load_document(file_path: Path) -> list[LoadedDocument]:
    """Load a single file via its registered loader.

    Raises UnsupportedFileTypeError if no loader matches the extension —
    callers that need to skip-and-log rather than crash (the real ingestion
    pipeline, built in 1.3.4) should catch this explicitly.
    """
    loader = get_loader_for_path(file_path)
    if loader is None:
        raise UnsupportedFileTypeError(
            f"No loader registered for extension '{file_path.suffix}' ({file_path})"
        )
    return loader.load(file_path)


def load_documents(source_dir: str) -> list[LoadedDocument]:
    """Directory-walk compatibility shim for rag_pipeline_v0.py.

    Restores Story 1.4's load_documents() behavior: walks a directory and
    loads every .md file via TextLoader (raw plain-text reading) —
    deliberately NOT routed through the new MarkdownLoader plugin
    (UnstructuredMarkdownLoader), which parses Markdown structure
    differently and would change extraction output vs. what's already
    indexed in production. .txt files are NOT loaded here — the original
    production behavior only ever globbed *.md (confirmed via
    test_document_loader.py's fixture), not .txt as I'd previously
    assumed. Empty files are skipped. Full multi-format directory
    walking (dispatching every format to its dedicated loader, per-file
    error isolation, ingestion summary) is 1.3.4's job, not this shim's.
    """
    from eai.loaders.text import TextFileLoader

    text_loader = TextFileLoader()
    docs: list[LoadedDocument] = []
    for entry in sorted(os.listdir(source_dir)):
        path = Path(source_dir) / entry
        if path.suffix.lower() != ".md":
            continue
        for doc in text_loader.load(path):
            if doc.content.strip():
                docs.append(doc)
    return docs
