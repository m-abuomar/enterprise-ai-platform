"""
Sub 1.1.4 — Shared adapter interface wrapping the three vector DB
implementations (src/vector_store.py, src/vector_store_qdrant.py,
src/vector_store_pgvector.py) behind a common connect/upsert/query
shape, so the comparison runner treats all three uniformly.

As of 1.2.3: same self-registering registry pattern as src/eai/chunking/base.py
and src/eai/embeddings/base.py, for consistency. Concrete adapters live in
src/eai/vector_db/adapters/ and register themselves via @VECTOR_DB_ADAPTERS.register
on import — adding a new vector DB never requires editing this file.

Each adapter takes an EmbeddingProvider explicitly (constructor arg),
since embedder.dimension now varies by provider rather than being a
fixed 384 — connect() creates/gets the DB-native collection/table sized
for that embedder's dimension.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from eai.chunking.chunk import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.registry import Registry
from eai.settings import DEFAULT_MAX_RESULTS

if TYPE_CHECKING:
    from eai.settings import AppConfig


class VectorDBAdapter:
    """Common interface all vector DB adapters implement."""

    name: str

    def __init__(self, embedder: EmbeddingProvider, max_results: int = DEFAULT_MAX_RESULTS):
        if max_results < 1:
            raise ValueError(f"max_results must be at least 1 (got {max_results})")
        self.embedder = embedder
        self.max_results = max_results

    @classmethod
    def from_config(cls, config: AppConfig, embedder: EmbeddingProvider) -> VectorDBAdapter:
        """Build the adapter from config.yml. The embedder is passed in, so the caller's
        model is not loaded a second time."""
        return cls(embedder, max_results=config.retrieval.max_results)

    def _check_k(self, k: int) -> None:
        """Every adapter calls this first in query(), so the cap holds however the
        adapter was built."""
        if k < 1:
            raise ValueError(f"k must be at least 1 (got {k})")
        if k > self.max_results:
            raise ValueError(f"k ({k}) exceeds max_results ({self.max_results}) for this adapter")

    def _reject_doc_type(self, method: str, doc_type: str | None) -> None:
        """Qdrant and pgvector call this first in query() and get_all_chunks(): doc_type
        filtering is Chroma-only, because the two are comparison-only adapters (see
        notes/rag-v1-retrieval-generation-overview.md, 1.4.4 Decisions). Chroma never calls
        it."""
        if doc_type is not None:
            raise NotImplementedError(
                f"{type(self).__name__}.{method}() does not support doc_type filtering "
                "(Chroma-only)"
            )

    def connect(self) -> None:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError

    def upsert(self, chunks: list[Chunk]) -> int:
        raise NotImplementedError

    def query(self, query_text: str, k: int = 3, doc_type: str | None = None) -> dict:
        raise NotImplementedError

    def get_ids_for_source(self, source_id: str) -> set[str]:
        """Return the set of chunk.id values currently stored for this
        source document. Used to detect orphaned chunks when a document
        is re-ingested after editing (1.2.4) — the content-hash IDs of
        unchanged chunks stay the same, but a changed paragraph produces
        a new ID, leaving the old one stranded unless something notices
        it's no longer in the new chunk set.

        Returns chunk.id strings regardless of the DB's internal ID
        representation (e.g. Qdrant's int point IDs) — each adapter is
        responsible for mapping back to the original string."""
        raise NotImplementedError

    def get_all_known_sources(self) -> set[str]:
        """Return every distinct `source` value currently stored across
        ALL documents (not scoped to one source_id, unlike
        get_ids_for_source). Used to detect source files that were
        deleted from disk without an explicit re-ingest, so their
        orphaned chunks can be cleaned up (1.3.4) — closes the gap
        reconcile_source_chunks() alone doesn't cover, since it only
        ever reconciles sources it's explicitly handed."""
        raise NotImplementedError

    def delete(self, ids: set[str]) -> int:
        """Delete chunks by chunk.id (same string ID space as
        get_ids_for_source, not the DB's internal representation).
        Returns the number deleted."""
        raise NotImplementedError

    def get_all_chunks(self, doc_type: str | None = None) -> list[Chunk]:
        """Return every chunk currently stored, optionally filtered by
        doc_type. Used by hybrid search (Story 1.5) to build a BM25 index
        over the same chunk universe as vector search — query() alone
        can't supply this, since it's similarity search, not a full dump.

        Full-scan cost caveat is the same as get_all_known_sources()."""
        raise NotImplementedError

    def get_chunks_for_source(self, source_id: str, chunk_index: int | None = None) -> list[Chunk]:
        """Chunks of one source sorted by chunk_index; with chunk_index, only that one.

        An empty list when the source (or that index) is unknown."""
        raise NotImplementedError

    def get_all_sources_info(self, doc_type: str | None = None) -> list[dict]:
        """One {"source", "doc_type", "chunk_count"} per source, sorted by source name.

        doc_type restricts the result to sources of that type; None means every source."""
        raise NotImplementedError

    def get_chunk(self, chunk_id: str) -> Chunk | None:
        """One chunk by id, or None when the id is unknown."""
        raise NotImplementedError

    def get_source_info(self, source_id: str) -> dict | None:
        """{"source", "doc_type", "chunk_count"} for one source, or None when unknown."""
        raise NotImplementedError

    def count(self) -> int:
        """Return the number of chunks currently stored. Used by the MCP server
        (2.2.3) to report an empty collection before searching. Chroma only for now,
        like get_all_chunks()."""
        raise NotImplementedError


# Filled on the first lookup, which imports the plugin modules (see eai.registry). Each one
# is decorated with @VECTOR_DB_ADAPTERS.register("<name>"). A duplicate name raises ValueError.
VECTOR_DB_ADAPTERS: Registry[type[VectorDBAdapter]] = Registry(
    "vector DB adapter", set_name=True, plugins="eai.vector_db.adapters"
)


def get_all_adapters(
    embedder: EmbeddingProvider, max_results: int = DEFAULT_MAX_RESULTS
) -> list[VectorDBAdapter]:
    """Fresh instance of every registered adapter — fresh instances
    avoid any accidental state leaking between runs. All returned
    adapters share the SAME embedder instance, so a comparison run is
    apples-to-apples (same model, same dimension) across DBs.

    Requires eai.vector_db.adapters to have been imported first (so
    registration has happened).
    """
    return [cls(embedder, max_results=max_results) for cls in VECTOR_DB_ADAPTERS.values()]


def get_adapter(
    name: str, embedder: EmbeddingProvider, max_results: int = DEFAULT_MAX_RESULTS
) -> VectorDBAdapter:
    """Resolve a single adapter by name — for callers that want one
    specific DB rather than the full comparison set."""
    return VECTOR_DB_ADAPTERS.create(name, embedder, max_results=max_results)


def get_adapter_from_config(config: AppConfig, embedder: EmbeddingProvider) -> VectorDBAdapter:
    """The adapter that config.yml names, built by its from_config(). Not yet connected."""
    return VECTOR_DB_ADAPTERS.require(config.vector_db).from_config(config, embedder)


def reconcile_source_chunks(
    adapter: VectorDBAdapter, source_id: str, new_chunks: list[Chunk]
) -> dict:
    """Re-ingest a single source document's chunks, deleting anything
    orphaned by an edit rather than leaving stale chunks alongside the
    new ones (1.2.4 — the trade-off flagged/deferred in 1.2.3).

    Content-hash chunk IDs already make unchanged content idempotent
    (same ID -> overwrite, not duplicate). This handles the other half:
    a changed paragraph produces a NEW id, so the OLD id for that same
    position needs explicit cleanup, or it lingers in the collection
    forever as a stale, orphaned entry.

    Scoped to one source document at a time — comparing the full old
    vs. new ID set only makes sense within a single document's chunks,
    not across the whole corpus.
    """
    existing_ids = adapter.get_ids_for_source(source_id)
    new_ids = {c.id for c in new_chunks}
    orphaned_ids = existing_ids - new_ids

    n_deleted = adapter.delete(orphaned_ids) if orphaned_ids else 0
    n_upserted = adapter.upsert(new_chunks)

    return {"source_id": source_id, "upserted": n_upserted, "deleted": n_deleted}
