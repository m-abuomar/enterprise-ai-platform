import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path

logger = logging.getLogger(__name__)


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


class IngestionResult:
    """Per-run report from load_documents(): what loaded, what was skipped
    as unsupported, and what errored — so a batch run's outcome is fully
    visible rather than silently swallowed or aborting on the first bad file."""

    def __init__(self):
        self.loaded: list[tuple[Path, int]] = []  # (path, document count)
        self.skipped_unsupported: list[Path] = []
        self.errored: list[tuple[Path, Exception]] = []

    def summary(self) -> str:
        lines = [
            f"Ingestion summary: {len(self.loaded)} file(s) loaded, "
            f"{len(self.skipped_unsupported)} skipped (unsupported), "
            f"{len(self.errored)} errored"
        ]
        for path, exc in self.errored:
            lines.append(f"  ERROR  {path}: {exc}")
        for path in self.skipped_unsupported:
            lines.append(f"  SKIP   {path} (unsupported extension)")
        return "\n".join(lines)


def load_documents(source_dir: str) -> tuple[list[LoadedDocument], IngestionResult]:
    """Walk source_dir (non-recursive, top-level files only) and dispatch
    every file through its registered loader (all formats — PDF/DOCX/
    Markdown/TXT — via get_loader_for_path()).

    Per-file errors and unsupported extensions are isolated and reported
    via the returned IngestionResult, not raised — one bad or unrecognized
    file never aborts the whole batch. Empty documents (blank content
    after stripping) are silently dropped, matching the original Story 1.4
    behavior.

    As of 1.3.4: this replaces the 1.3.3 compatibility shim, which was
    scoped to .md-only raw-text reading. .md now goes through the
    MarkdownLoader plugin like every other format (see 1.3.4 Decision 1
    in notes/rag-v1-ingestion-overview.md) — expect one-time re-indexing
    churn in reconcile_source_chunks() the first time this runs against
    previously-.txt-shim-indexed content, since content-hash chunk IDs
    will differ slightly between raw-text and unstructured-parsed output.
    """
    result = IngestionResult()
    docs: list[LoadedDocument] = []

    for entry in sorted(os.listdir(source_dir)):
        path = Path(source_dir) / entry
        if not path.is_file():
            continue

        loader = get_loader_for_path(path)
        if loader is None:
            result.skipped_unsupported.append(path)
            logger.info("Skipping unsupported file: %s", path)
            continue

        try:
            loaded = [d for d in loader.load(path) if d.content.strip()]
        except Exception as exc:  # noqa: BLE001 — deliberately broad: isolate any loader failure
            result.errored.append((path, exc))
            logger.warning("Failed to load %s: %s", path, exc)
            continue

        # Normalize `source` to the filename only, overriding whatever
        # the underlying loader defaulted it to (the literal path
        # string passed in, which varies with source_dir's format —
        # relative vs absolute, host vs container mount root). Left
        # unnormalized, that variation causes get_all_known_sources()
        # -based orphan detection to see a different `source` across
        # runs and wrongly treat live content as deleted (found live:
        # a run under an absolute container path treated every
        # previously-relative-path-indexed file as orphaned).
        for doc in loaded:
            doc.metadata["source"] = entry  # or path.name

        docs.extend(loaded)
        result.loaded.append((path, len(loaded)))

    return docs, result
