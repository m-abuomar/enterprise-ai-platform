"""Loading every supported file in a folder."""

import logging
import os
from pathlib import Path

from eai.loaders.base import get_loader_for_path
from eai.loaders.doc_type import infer_doc_type
from eai.loaders.document import LoadedDocument
from eai.loaders.result import IngestionResult

logger = logging.getLogger(__name__)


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
