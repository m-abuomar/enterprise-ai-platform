"""
Chroma adapter — implements VectorDBAdapter directly against the Chroma
client, rather than wrapping a separate vector_store.py module.

As of 1.2.4: merged src/vector_store.py's implementation in here.
Every real caller (rag/ingestion.py, compare_vector_dbs.py,
reset_vector_db.py) already went through this adapter, not the raw
module directly — the only thing lost is vector_store.py's own
standalone __main__ smoke test, which rag/ingestion.py already
duplicates. Consolidating now (rather than in 1.2.6) means 1.2.5
writes tests against this final shape once, not twice.

Connects to the Chroma service set up in Story 0.4.2.

Chunk IDs are content-hash-derived (eai.chunking.chunk.make_chunk_id via the
Chunk dataclass), not index-based — fixes the stale-duplicate-chunk
issue from Story 1.1.4: same content re-indexed produces the same ID
(safe upsert); changed content produces a different ID. See
get_ids_for_source()/delete() below for how 1.2.4 handles the other
half of that: cleaning up chunks orphaned by an edited document.

MIGRATION NOTE (1.2.3): collections indexed under the old
{filename_hash}_{chunk_index} scheme are not overwritten by the new
content-hash IDs — they're structurally different strings. Use
`python -m eai.scripts.vector_db.reset_vector_db --db chroma` once before re-indexing
under the new scheme.
"""

from __future__ import annotations

import chromadb

from eai.chunking.chunk import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.settings import DEFAULT_MAX_RESULTS, DeploymentSettings
from eai.vector_db.base import VECTOR_DB_ADAPTERS, VectorDBAdapter

DEFAULT_COLLECTION = "capstone_docs"


@VECTOR_DB_ADAPTERS.register("chroma")
class ChromaAdapter(VectorDBAdapter):
    def __init__(
        self,
        embedder: EmbeddingProvider,
        collection_name: str = DEFAULT_COLLECTION,
        max_results: int = DEFAULT_MAX_RESULTS,
    ):
        """collection_name defaults to the production collection, but
        is overridable — needed for test isolation (a dedicated test
        collection, not production data). This was implicit in the
        original vector_store.py's get_or_create_collection(name=...)
        parameter, lost when 1.2.4 hardcoded connect() to
        DEFAULT_COLLECTION; restored here once test-writing (1.2.5)
        surfaced the regression."""
        super().__init__(embedder, max_results=max_results)
        self.collection_name = collection_name

    def connect(self) -> None:
        """
        Connect to Chroma using DeploymentSettings (chroma_host/chroma_port,
        sourced from .env — CHROMA_HOST/CHROMA_PORT).

        Defaults match the Docker-internal address (chroma:8000) set in
        .env.example. Override to localhost:8001 when running from the
        host venv path outside Docker.
        """
        deployment = DeploymentSettings()
        self.client = chromadb.HttpClient(host=deployment.chroma_host, port=deployment.chroma_port)
        self.collection = self.client.get_or_create_collection(self.collection_name)

    def reset(self) -> None:
        self.client.delete_collection(self.collection.name)
        self.collection = self.client.get_or_create_collection(self.collection_name)

    def upsert(self, chunks: list[Chunk]) -> int:
        """
        Embed and upsert chunks into the collection.

        Idempotent: chunk.id is content-hash-derived, so re-running on
        unchanged content overwrites the same entries rather than
        duplicating them. If a source document is edited, its chunks
        get new IDs — the old, now-orphaned IDs are NOT cleaned up
        here; see get_ids_for_source()/delete() and
        eai.vector_db.reconcile.reconcile_source_chunks (1.2.4).
        """
        if not chunks:
            return 0

        texts = [c.text for c in chunks]
        embeddings = self.embedder.embed(texts)

        ids = [c.id for c in chunks]
        metadatas = [
            {"source": c.source_id, "chunk_index": c.chunk_index, **c.metadata} for c in chunks
        ]

        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )
        return len(chunks)

    def query(self, query_text: str, k: int = 5, doc_type: str | None = None) -> dict:
        """
        Embed a query and retrieve the top-k nearest chunks.

        Uses self.embedder — the SAME provider used to index this
        collection, guaranteed by construction since both upsert() and
        query() read from the same adapter instance.

        doc_type: optional filter on chunk metadata's doc_type field
        ("primary" | "meta", set at ingestion — see
        loaders/doc_type.py::infer_doc_type()). Pass "primary" to exclude
        process/meta documentation from generation queries without removing
        it from the index (see notes/rag-v1-retrieval-generation-overview.md,
        1.4.4 Decisions). None (default) searches the full corpus, unchanged
        from pre-1.4.4 behavior.
        """
        self._check_k(k)
        query_embedding = self.embedder.embed([query_text])
        where = {"doc_type": doc_type} if doc_type else None

        return self.collection.query(
            query_embeddings=query_embedding,
            n_results=k,
            where=where,
        )

    def get_ids_for_source(self, source_id: str) -> set[str]:
        """Chroma's `where` filter matches against the `source`
        metadata field set during upsert() — its native IDs are
        already chunk.id strings, no translation needed."""
        result = self.collection.get(where={"source": source_id})
        return set(result["ids"])

    def get_all_known_sources(self) -> set[str]:
        """Pulls every stored metadata entry and dedupes the `source`
        field — no native DISTINCT-over-metadata query in Chroma's
        client, so this is a full scan. Fine at this corpus size; worth
        revisiting if the collection grows large enough for get()'s
        default result set to matter."""
        result = self.collection.get(include=["metadatas"])
        return {m["source"] for m in result["metadatas"]}

    def delete(self, ids: set[str]) -> int:
        if not ids:
            return 0
        self.collection.delete(ids=list(ids))
        return len(ids)

    def get_all_chunks(self, doc_type: str | None = None) -> list[Chunk]:
        """Full scan reconstructing Chunk objects from stored
        documents/metadatas. Reverses the {"source": ..., "chunk_index":
        ..., **c.metadata} shape written in upsert() — everything besides
        source/chunk_index goes back into Chunk.metadata."""
        where = {"doc_type": doc_type} if doc_type else None
        result = self.collection.get(include=["documents", "metadatas"], where=where)

        return self._to_chunks(result)

    def count(self) -> int:
        """Number of chunks in the collection (one call, no scan)."""
        return self.collection.count()

    @staticmethod
    def _to_chunks(result: dict) -> list[Chunk]:
        """Rebuild Chunk objects from a collection.get() result (documents and metadatas)."""
        chunks = []
        for cid, text, meta in zip(result["ids"], result["documents"], result["metadatas"]):
            meta = dict(meta or {})
            source_id = meta.pop("source", "")
            chunk_index = meta.pop("chunk_index", 0)
            chunks.append(
                Chunk(
                    id=cid, text=text, source_id=source_id, chunk_index=chunk_index, metadata=meta
                )
            )
        return chunks

    def get_chunks_for_source(self, source_id: str, chunk_index: int | None = None) -> list[Chunk]:
        """Chunks of one source sorted by chunk_index; with chunk_index, only that one."""
        if chunk_index is None:
            where = {"source": source_id}
        else:
            where = {"$and": [{"source": source_id}, {"chunk_index": chunk_index}]}
        result = self.collection.get(include=["documents", "metadatas"], where=where)
        return sorted(self._to_chunks(result), key=lambda c: c.chunk_index)

    def get_all_sources_info(self, doc_type: str | None = None) -> list[dict]:
        """One entry per source, from metadata only (no document text is read)."""
        where = {"doc_type": doc_type} if doc_type else None
        result = self.collection.get(include=["metadatas"], where=where)
        return self._group_sources(result["metadatas"])

    @staticmethod
    def _group_sources(metadatas) -> list[dict]:
        """Group chunk metadatas into {"source", "doc_type", "chunk_count"}, sorted by source.

        doc_type is taken from the first chunk seen for each source."""
        grouped: dict[str, dict] = {}
        for meta in metadatas:
            meta = meta or {}
            source = meta.get("source", "")
            entry = grouped.setdefault(
                source, {"source": source, "doc_type": meta.get("doc_type"), "chunk_count": 0}
            )
            entry["chunk_count"] += 1
        return [grouped[name] for name in sorted(grouped)]

    def get_chunk(self, chunk_id: str) -> Chunk | None:
        """One chunk by id, or None when the id is unknown."""
        result = self.collection.get(ids=[chunk_id], include=["documents", "metadatas"])
        chunks = self._to_chunks(result)
        return chunks[0] if chunks else None

    def get_source_info(self, source_id: str) -> dict | None:
        """doc_type and chunk_count of one source (metadata only), or None when unknown."""
        result = self.collection.get(include=["metadatas"], where={"source": source_id})
        sources = self._group_sources(result["metadatas"])
        return sources[0] if sources else None
