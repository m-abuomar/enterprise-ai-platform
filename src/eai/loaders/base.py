import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path

from eai.registry import Registry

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


# Keyed by lower-case file extension (".pdf"). The values are loader instances, one per class,
# shared by every extension that class declares. A duplicate extension still replaces the
# earlier loader silently (the behaviour before the shared Registry); 2.5.7 changes that.
DOCUMENT_LOADERS: Registry[DocumentLoader] = Registry(
    "document loader", duplicates="overwrite", set_name=False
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


def infer_doc_type(source_filename: str) -> str:
    """Classify a source file as 'meta' (process/progress documentation
    that discusses the RAG pipeline's own findings and limitations) or
    'primary' (actual project knowledge). Path-based, not content-based —
    simple and deterministic. Used to exclude meta docs from the default
    generation query (see notes/rag-v1-retrieval-generation-overview.md,
    1.4.4 Decisions) without removing them from the index — they remain
    fully searchable when explicitly queried.
    """
    # Callers may provide either a bare filename or a path, and source names
    # should be classified consistently regardless of case.
    filename = Path(source_filename).name.lower()
    meta_filenames = {"capstone-progress-log.md"}
    return "meta" if filename.endswith("-overview.md") or filename in meta_filenames else "primary"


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

    `source` metadata is normalized to the bare filename (`entry`), NOT
    the loader's default (the literal path string), regardless of
    whether source_dir is relative or absolute — required for
    get_all_known_sources()-based orphan detection to work correctly
    across differently-invoked runs (see 1.3.4 section in
    notes/rag-v1-ingestion-overview.md for the bug this fixes).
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

        for doc in loaded:
            doc.metadata["source"] = entry
            doc.metadata["doc_type"] = infer_doc_type(entry)

        docs.extend(loaded)
        result.loaded.append((path, len(loaded)))

    return docs, result
