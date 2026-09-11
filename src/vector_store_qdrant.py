"""
Sub 1.1.3 — Qdrant connect/upsert/query, mirroring src/vector_store.py's
Chroma implementation so all three vector DBs share the same interface
for a fair comparison.

As of 1.2.3: embedding is via an explicit EmbeddingProvider passed by
the caller (not resolved internally) — same design as vector_store.py.
Collection vector size is read from embedder.dimension, not hardcoded,
since it now varies by provider (384 for sentence_transformers, 768 for
ollama). See notes/embeddings-chunking-overview.md.
"""

import hashlib
import os

from qdrant_client import QdrantClient
from qdrant_client.http.models import PointStruct
from qdrant_client.models import Distance, VectorParams

from src.chunking import Chunk
from src.embeddings import EmbeddingProvider

DEFAULT_COLLECTION = "capstone_docs"


def get_client() -> QdrantClient:
    """
    Connect to Qdrant using QDRANT_HOST/QDRANT_PORT env vars.

    Defaults match the Docker-internal address (qdrant:6333) set in
    .env.example. Override to localhost when running from the host venv
    path outside Docker.
    """
    host = os.environ.get("QDRANT_HOST", "qdrant")
    port = int(os.environ.get("QDRANT_PORT", "6333"))
    return QdrantClient(host=host, port=port)


def get_or_create_collection(
    client: QdrantClient,
    embedder: EmbeddingProvider,
    name: str = DEFAULT_COLLECTION,
):
    """
    Get or create a Qdrant collection. Idempotent — safe to call
    repeatedly. Vector size comes from embedder.dimension, not a fixed
    constant, so switching providers doesn't silently create a
    mismatched collection. Returns the collection name (Qdrant has no
    collection "object" the way Chroma does — operations take the name
    directly).

    NOTE: if a collection already exists under `name` with a DIFFERENT
    vector size than embedder.dimension (e.g. created with
    sentence_transformers, now called with ollama), Qdrant will reject
    upserts with a dimension-mismatch error. Use reset() (see
    VectorDBAdapter) to recreate the collection for a new provider.
    """
    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=embedder.dimension, distance=Distance.COSINE),
        )
    return name


def _stable_point_id(chunk_id_str: str) -> int:
    """
    Qdrant point IDs must be an unsigned int or UUID, not an arbitrary
    string like Chroma/pgvector accept — hash the content-hash chunk ID
    (src.chunking.make_chunk_id) down to a stable positive int, so all
    three DBs still derive their ID from the same source.
    """
    return int(hashlib.sha256(chunk_id_str.encode()).hexdigest()[:12], 16)


def upsert_chunks(
    collection_name: str,
    chunks: list[Chunk],
    embedder: EmbeddingProvider,
    client: QdrantClient | None = None,
) -> int:
    """
    Embed and upsert chunks into the collection.

    Idempotent: chunk.id is content-hash-derived, so re-running on
    unchanged content overwrites existing points (same derived point
    ID) rather than duplicating them.
    """
    if not chunks:
        return 0
    if client is None:
        client = get_client()

    texts = [c.text for c in chunks]
    embeddings = embedder.embed(texts)

    points = [
        PointStruct(
            id=_stable_point_id(chunk.id),
            vector=emb,
            payload={
                "text": chunk.text,
                "source": chunk.source_id,
                "chunk_index": chunk.chunk_index,
            },
        )
        for chunk, emb in zip(chunks, embeddings)
    ]

    client.upsert(collection_name=collection_name, points=points)
    return len(chunks)


def query(
    collection_name: str,
    query_text: str,
    embedder: EmbeddingProvider,
    k: int = 3,
    client: QdrantClient | None = None,
) -> dict:
    """
    Embed a query and retrieve the top-k nearest chunks.

    `embedder` must be the SAME provider used to index this collection —
    caller's responsibility, not validated here (would need a metadata
    lookup Qdrant doesn't provide out of the box).

    Returns a dict shaped like {"documents": [...], "metadatas": [...],
    "distances": [...]} to match src/vector_store.py's Chroma return
    shape, so comparison code can treat all three DBs uniformly.
    """
    if client is None:
        client = get_client()

    query_embedding = embedder.embed([query_text])[0]

    response = client.query_points(collection_name=collection_name, query=query_embedding, limit=k)
    results = response.points

    return {
        "documents": [[r.payload["text"] for r in results]],
        "metadatas": [
            [
                {"source": r.payload["source"], "chunk_index": r.payload["chunk_index"]}
                for r in results
            ]
        ],
        "distances": [
            [1 - r.score for r in results]
        ],  # cosine similarity -> distance, for comparability with Chroma
    }


if __name__ == "__main__":
    import os
    from pathlib import Path

    import src.chunking_strategies  # noqa: F401 — registers chunking strategies
    import src.embedding_providers  # noqa: F401 — registers embedding providers
    from src.chunking import get_chunking_strategy
    from src.document_loader import load_documents
    from src.embeddings import get_embedding_provider

    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s)")

    strategy = get_chunking_strategy(
        os.environ.get("CHUNKING_STRATEGY", "recursive"),
        chunk_size=int(os.environ.get("CHUNK_SIZE", "500")),
        chunk_overlap=int(os.environ.get("CHUNK_OVERLAP", "50")),
    )
    chunks: list[Chunk] = []
    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.page_content, source_id=source_id))
    print(f"Split into {len(chunks)} chunk(s) via '{strategy.name}' strategy")

    embedder = get_embedding_provider(
        os.environ.get("EMBEDDING_PROVIDER", "sentence_transformers"),
        model_name=os.environ.get("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2"),
    )

    client = get_client()
    collection_name = get_or_create_collection(client, embedder)

    n_indexed = upsert_chunks(collection_name, chunks, embedder, client=client)
    print(f"Indexed {n_indexed} chunk(s) into '{collection_name}'")

    test_query = "How does Docker Compose handle container restarts?"
    results = query(collection_name, test_query, embedder, k=3, client=client)

    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])
