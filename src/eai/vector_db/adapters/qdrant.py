"""
Qdrant adapter — implements VectorDBAdapter directly against the
Qdrant client, rather than wrapping a separate vector_store_qdrant.py
module. See vector_db/adapters/chroma.py's docstring for why this
consolidation happened in 1.2.4 rather than being deferred to 1.2.6.

Qdrant point IDs must be an unsigned int or UUID, not an arbitrary
string like Chroma/pgvector accept — _stable_point_id() hashes the
content-hash chunk.id string down to a stable positive int. Payload
also stores chunk_id (the original string) so get_ids_for_source()/
delete() can operate in the same chunk.id string space every other
adapter uses — Qdrant is the only one of the three where the DB's
native ID isn't already that string.
"""

from __future__ import annotations

import hashlib

from qdrant_client import QdrantClient
from qdrant_client.http.models import PointStruct
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, VectorParams

from eai.chunking.base import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.settings import DEFAULT_MAX_RESULTS, DeploymentSettings
from eai.vector_db.base import VECTOR_DB_ADAPTERS, VectorDBAdapter

DEFAULT_COLLECTION = "capstone_docs"


def _stable_point_id(chunk_id_str: str) -> int:
    """Hash a content-hash chunk.id string down to a stable positive
    int, since Qdrant point IDs can't be arbitrary strings."""
    return int(hashlib.sha256(chunk_id_str.encode()).hexdigest()[:12], 16)


@VECTOR_DB_ADAPTERS.register("qdrant")
class QdrantAdapter(VectorDBAdapter):
    def __init__(
        self,
        embedder: EmbeddingProvider,
        collection_name: str = DEFAULT_COLLECTION,
        max_results: int = DEFAULT_MAX_RESULTS,
    ):
        """collection_name overridable for test isolation — see
        ChromaAdapter's __init__ docstring for why."""
        super().__init__(embedder, max_results=max_results)
        self.collection_name = collection_name

    def connect(self) -> None:
        """
        Connect to Qdrant using DeploymentSettings (qdrant_host/qdrant_port,
        sourced from .env — QDRANT_HOST/QDRANT_PORT).

        Defaults match the Docker-internal address (qdrant:6333) set in
        .env.example. Override to localhost when running from the host
        venv path outside Docker.
        """
        deployment = DeploymentSettings()
        self.client = QdrantClient(host=deployment.qdrant_host, port=deployment.qdrant_port)
        self.collection_name = self._get_or_create_collection()

    def _get_or_create_collection(self) -> str:
        """
        Idempotent — safe to call repeatedly. Vector size comes from
        self.embedder.dimension, not a fixed constant, so switching
        providers doesn't silently create a mismatched collection.

        NOTE: if a collection already exists with a DIFFERENT vector
        size than self.embedder.dimension, Qdrant will reject upserts
        with a dimension-mismatch error — call reset() first.
        """
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=self.embedder.dimension, distance=Distance.COSINE),
            )
        return self.collection_name

    def reset(self) -> None:
        if self.client.collection_exists(self.collection_name):
            self.client.delete_collection(self.collection_name)
        self.collection_name = self._get_or_create_collection()

    def upsert(self, chunks: list[Chunk]) -> int:
        """
        Idempotent: chunk.id is content-hash-derived, so re-running on
        unchanged content overwrites existing points (same derived
        point ID) rather than duplicating them.
        """
        if not chunks:
            return 0

        texts = [c.text for c in chunks]
        embeddings = self.embedder.embed(texts)

        points = [
            PointStruct(
                id=_stable_point_id(chunk.id),
                vector=emb,
                payload={
                    "chunk_id": chunk.id,
                    "text": chunk.text,
                    "source": chunk.source_id,
                    "chunk_index": chunk.chunk_index,
                },
            )
            for chunk, emb in zip(chunks, embeddings)
        ]

        self.client.upsert(collection_name=self.collection_name, points=points)
        return len(chunks)

    def query(self, query_text: str, k: int = 3, doc_type: str | None = None) -> dict:
        """
        Returns a dict shaped like {"documents": [...], "metadatas":
        [...], "distances": [...]} to match Chroma's return shape, so
        comparison code can treat all three DBs uniformly.
        """
        self._check_k(k)
        if doc_type is not None:
            raise NotImplementedError(
                "doc_type filtering is Chroma-only for v1 (comparison-only adapters not "
                "extended — see notes/rag-v1-retrieval-generation-overview.md, 1.4.4 Decisions)"
            )

        query_embedding = self.embedder.embed([query_text])[0]

        response = self.client.query_points(
            collection_name=self.collection_name, query=query_embedding, limit=k
        )
        results = response.points

        return {
            "documents": [[r.payload["text"] for r in results]],
            "metadatas": [
                [
                    {"source": r.payload["source"], "chunk_index": r.payload["chunk_index"]}
                    for r in results
                ]
            ],
            "distances": [[1 - r.score for r in results]],  # cosine sim -> distance
        }

    def get_ids_for_source(self, source_id: str) -> set[str]:
        """Returns chunk.id strings (from the chunk_id payload field),
        NOT Qdrant's internal hashed int point IDs."""
        ids: set[str] = set()
        next_offset = None
        while True:
            points, next_offset = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=Filter(
                    must=[FieldCondition(key="source", match=MatchValue(value=source_id))]
                ),
                with_payload=["chunk_id"],
                limit=256,
                offset=next_offset,
            )
            ids.update(p.payload["chunk_id"] for p in points)
            if next_offset is None:
                break
        return ids

    def get_all_known_sources(self) -> set[str]:
        """Same scroll pattern as get_ids_for_source(), but unfiltered —
        walks every point and dedupes the `source` payload field."""
        sources: set[str] = set()
        next_offset = None
        while True:
            points, next_offset = self.client.scroll(
                collection_name=self.collection_name,
                with_payload=["source"],
                limit=256,
                offset=next_offset,
            )
            sources.update(p.payload["source"] for p in points)
            if next_offset is None:
                break
        return sources

    def delete(self, ids: set[str]) -> int:
        """Takes chunk.id strings — re-derives each one's hashed point
        ID via _stable_point_id(), same as upsert() does, so callers
        never need to know Qdrant uses a different native ID scheme
        than the other two DBs."""
        if not ids:
            return 0
        point_ids = [_stable_point_id(chunk_id) for chunk_id in ids]
        self.client.delete(collection_name=self.collection_name, points_selector=point_ids)
        return len(ids)

    def get_all_chunks(self, doc_type: str | None = None) -> list[Chunk]:
        """Not implemented for Qdrant in v1 (hybrid search comparison
        scoped to Chroma only — see doc_type guard on query() for the
        same precedent). Uses the scroll pattern from
        get_ids_for_source()/get_all_known_sources() if implemented
        later: walk with with_payload=["chunk_id", "text", "source",
        "chunk_index"] and reconstruct Chunk objects, filtering on the
        payload's doc_type field if present."""
        if doc_type is not None:
            raise NotImplementedError(
                "doc_type filtering is Chroma-only for v1 (see query()'s guard)"
            )
        raise NotImplementedError("get_all_chunks() not implemented for QdrantAdapter")
