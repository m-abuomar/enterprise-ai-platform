"""
Sub 1.1.3 — Qdrant connect/upsert/query, mirroring src/vector_store.py's
Chroma implementation so all three vector DBs share the same interface
for a fair comparison.

Uses the same sentence-transformers embedding model and deterministic
chunk-ID scheme as src/vector_store.py — required for idempotent upserts
and for comparing retrieval results meaningfully across DBs.
"""

import hashlib
import os

from langchain_core.documents import Document
from qdrant_client import QdrantClient
from qdrant_client.http.models import PointStruct
from qdrant_client.models import Distance, VectorParams

from src.document_loader import get_embedding_model
from src.vector_store import _chunk_id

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
    name: str = DEFAULT_COLLECTION,
    vector_size: int = 384,  # all-MiniLM-L6-v2 output dim
):
    """
    Get or create a Qdrant collection. Idempotent — safe to call
    repeatedly. Returns the collection name (Qdrant has no collection
    "object" the way Chroma does — operations take the name directly).
    """
    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )
    return name


def _stable_point_id(chunk_id_str: str) -> int:
    """
    Qdrant point IDs must be an unsigned int or UUID, not an arbitrary
    string like Chroma/pgvector accept — hash the shared string chunk ID
    down to a stable positive int so all three DBs still derive their ID
    from the same source (same file + chunk index).
    """
    return int(hashlib.sha256(chunk_id_str.encode()).hexdigest()[:12], 16)


def upsert_chunks(
    collection_name: str,
    chunks: list[Document],
    client: QdrantClient | None = None,
) -> int:
    """
    Embed and upsert chunks into the collection.

    Idempotent: re-running on the same chunks overwrites existing points
    (same derived point ID) rather than duplicating them.
    """
    if not chunks:
        return 0
    if client is None:
        client = get_client()

    model = get_embedding_model()
    texts = [c.page_content for c in chunks]
    embeddings = model.encode(texts).tolist()

    points = []
    for i, (chunk, emb) in enumerate(zip(chunks, embeddings)):
        source = chunk.metadata.get("source", "unknown")
        chunk_id_str = _chunk_id(source, i)
        points.append(
            PointStruct(
                id=_stable_point_id(chunk_id_str),
                vector=emb,
                payload={"text": chunk.page_content, "source": source, "chunk_index": i},
            )
        )

    client.upsert(collection_name=collection_name, points=points)
    return len(chunks)


def query(
    collection_name: str,
    query_text: str,
    k: int = 3,
    client: QdrantClient | None = None,
) -> dict:
    """
    Embed a query and retrieve the top-k nearest chunks.

    Returns a dict shaped like {"documents": [...], "metadatas": [...],
    "distances": [...]} to match src/vector_store.py's Chroma return
    shape, so comparison code can treat all three DBs uniformly.
    """
    if client is None:
        client = get_client()

    model = get_embedding_model()
    query_embedding = model.encode([query_text]).tolist()[0]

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
    from pathlib import Path

    from src.document_loader import chunk_documents, load_documents

    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s)")

    chunks = chunk_documents(documents)
    print(f"Split into {len(chunks)} chunk(s)")

    client = get_client()
    collection_name = get_or_create_collection(client)

    n_indexed = upsert_chunks(collection_name, chunks, client=client)
    print(f"Indexed {n_indexed} chunk(s) into '{collection_name}'")

    test_query = "How does Docker Compose handle container restarts?"
    results = query(collection_name, test_query, k=3, client=client)

    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])
