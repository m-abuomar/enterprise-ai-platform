"""
Chroma adapter — implements VectorDBAdapter directly against the Chroma
client, rather than wrapping a separate vector_store.py module.

As of 1.2.4: merged src/vector_store.py's implementation in here.
Every real caller (rag_pipeline_v0.py, vector_db_comparison.py,
reset_vector_db.py) already went through this adapter, not the raw
module directly — the only thing lost is vector_store.py's own
standalone __main__ smoke test, which rag_pipeline_v0.py already
duplicates. Consolidating now (rather than in 1.2.6) means 1.2.5
writes tests against this final shape once, not twice.

Connects to the Chroma service set up in Story 0.4.2.

Chunk IDs are content-hash-derived (eai.chunking.make_chunk_id via the
Chunk dataclass), not index-based — fixes the stale-duplicate-chunk
issue from Story 1.1.4: same content re-indexed produces the same ID
(safe upsert); changed content produces a different ID. See
get_ids_for_source()/delete() below for how 1.2.4 handles the other
half of that: cleaning up chunks orphaned by an edited document.

MIGRATION NOTE (1.2.3): collections indexed under the old
{filename_hash}_{chunk_index} scheme are not overwritten by the new
content-hash IDs — they're structurally different strings. Use
`python -m eai.scripts.reset_vector_db --db chroma` once before re-indexing
under the new scheme.
"""

from __future__ import annotations

import chromadb

from eai.chunking import Chunk
from eai.embeddings import EmbeddingProvider
from eai.settings import DeploymentSettings
from eai.vector_db_adapters import VectorDBAdapter, register_adapter

DEFAULT_COLLECTION = "capstone_docs"


@register_adapter("chroma")
class ChromaAdapter(VectorDBAdapter):
    def __init__(self, embedder: EmbeddingProvider, collection_name: str = DEFAULT_COLLECTION):
        """collection_name defaults to the production collection, but
        is overridable — needed for test isolation (a dedicated test
        collection, not production data). This was implicit in the
        original vector_store.py's get_or_create_collection(name=...)
        parameter, lost when 1.2.4 hardcoded connect() to
        DEFAULT_COLLECTION; restored here once test-writing (1.2.5)
        surfaced the regression."""
        super().__init__(embedder)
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
        eai.vector_db_adapters.reconcile_source_chunks (1.2.4).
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

    def query(self, query_text: str, k: int = 3) -> dict:
        """
        Embed a query and retrieve the top-k nearest chunks.

        Uses self.embedder — the SAME provider used to index this
        collection, guaranteed by construction since both upsert() and
        query() read from the same adapter instance.
        """
        query_embedding = self.embedder.embed([query_text])

        return self.collection.query(
            query_embeddings=query_embedding,
            n_results=k,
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
