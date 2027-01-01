"""Replacing one source document's chunks in a vector database."""

from eai.chunking.chunk import Chunk
from eai.vector_db.base import VectorDBAdapter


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
