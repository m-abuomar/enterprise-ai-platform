"""The loader contract, the registry by file extension and single-file loading."""

from abc import ABC, abstractmethod
from pathlib import Path

from eai.loaders.document import LoadedDocument
from eai.registry import Registry


class DocumentLoader(ABC):
    """Base class every format-specific loader plugin implements."""

    extensions: tuple[str, ...] = ()  # e.g. (".pdf",) — set by subclasses

    @abstractmethod
    def load(self, file_path: Path) -> list[LoadedDocument]: ...


# Keyed by lower-case file extension (".pdf"). The values are loader instances, one per class,
# shared by every extension that class declares. A duplicate extension raises ValueError
# (since 2.5.7; before that it replaced the earlier loader silently).
DOCUMENT_LOADERS: Registry[DocumentLoader] = Registry(
    "document loader", set_name=False, plugins="eai.loaders.formats"
)


def register_loader(cls):
    """Decorator: instantiates the loader and registers it against its
    declared extensions. Adding a new format = new file + this decorator,
    never editing this module."""
    instance = cls()
    for ext in instance.extensions:
        DOCUMENT_LOADERS.add(ext.lower(), instance)
    return cls


def get_loader_for_path(file_path: Path) -> DocumentLoader | None:
    return DOCUMENT_LOADERS.get(file_path.suffix.lower())


def get_supported_extensions() -> tuple[str, ...]:
    return tuple(DOCUMENT_LOADERS.names())


class UnsupportedFileTypeError(Exception):
    """Raised when no loader is registered for a file's extension."""


def load_document(file_path: Path) -> list[LoadedDocument]:
    """Load a single file via its registered loader.

    Raises UnsupportedFileTypeError if no loader matches the extension.
    load_documents() (plural, below) catches this itself for batch runs —
    call this directly only when you want a hard failure on an unknown type.
    """
    loader = get_loader_for_path(file_path)
    if loader is None:
        raise UnsupportedFileTypeError(
            f"No loader registered for extension '{file_path.suffix}' ({file_path})"
        )
    return loader.load(file_path)
