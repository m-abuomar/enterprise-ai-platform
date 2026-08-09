"""
Sub 0.4.4 — Vector storage + retrieval, extending the load -> split ->
embed pipeline from 0.4.3 with store -> retrieve, completing a minimal
end-to-end RAG loop.

Connects to the Chroma service set up in 0.4.2. Uses the same
sentence-transformers embedding model as document_loader.py (imported,
not re-instantiated) — indexing and querying must share one embedding
model, or similarity search silently breaks (see notes/rag-stack-overview.md).
"""

import hashlib
import os

import chromadb
from langchain_core.documents import Document

from src.document_loader import get_embedding_model

DEFAULT_COLLECTION = "capstone_docs"


def get_client() -> chromadb.HttpClient:
    """
    Connect to Chroma using CHROMA_HOST/CHROMA_PORT env vars.

    Defaults match the Docker-internal address (chroma:8000) set in
    .env.example. Override to localhost:8001 when running from the host
    venv path outside Docker.
    """
    host = os.environ.get("CHROMA_HOST", "chroma")
    port = int(os.environ.get("CHROMA_PORT", "8000"))
    return chromadb.HttpClient(host=host, port=port)


def get_or_create_collection(
    client: chromadb.HttpClient,
    name: str = DEFAULT_COLLECTION,
):
    """Get or create a Chroma collection. Idempotent — safe to call repeatedly."""
    return client.get_or_create_collection(name)


def _chunk_id(source: str, chunk_index: int) -> str:
    """
    Deterministic ID for a chunk, derived from its source file + index.

    The source path is normalized to just its filename before hashing —
    the same file indexed from the container (/app/notes/foo.md) and
    from the host venv (/home/user/.../notes/foo.md) must produce the
    same ID, or re-indexing from a different path duplicates the chunk
    instead of overwriting it (see notes/rag-stack-overview.md).
    """
    normalized_source = os.path.basename(source)
    source_hash = hashlib.sha256(normalized_source.encode()).hexdigest()[:12]
    return f"{source_hash}_{chunk_index}"


def upsert_chunks(
    collection,
    chunks: list[Document],
) -> int:
    """
    Embed and upsert chunks into the collection.

    Idempotent: re-running on the same chunks overwrites existing entries
    (same deterministic ID) rather than duplicating them. Metadata stores
    the source filename and chunk index, so retrieved results can be
    traced back to their origin.
    """
    if not chunks:
        return 0

    model = get_embedding_model()
    texts = [c.page_content for c in chunks]
    embeddings = model.encode(texts).tolist()

    ids = []
    metadatas = []
    for i, chunk in enumerate(chunks):
        source = chunk.metadata.get("source", "unknown")
        ids.append(_chunk_id(source, i))
        metadatas.append({"source": source, "chunk_index": i})

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )
    return len(chunks)


def query(
    collection,
    query_text: str,
    k: int = 3,
) -> dict:
    """
    Embed a query and retrieve the top-k nearest chunks.

    Uses the same embedding model as indexing (via get_embedding_model's
    module-level cache) — required for the similarity scores to be
    meaningful.
    """
    model = get_embedding_model()
    query_embedding = model.encode([query_text]).tolist()

    return collection.query(
        query_embeddings=query_embedding,
        n_results=k,
    )


if __name__ == "__main__":
    from pathlib import Path

    from src.document_loader import chunk_documents, load_documents

    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s)")

    chunks = chunk_documents(documents)
    print(f"Split into {len(chunks)} chunk(s)")

    client = get_client()
    collection = get_or_create_collection(client)

    n_indexed = upsert_chunks(collection, chunks)
    print(f"Indexed {n_indexed} chunk(s) into '{collection.name}'")
    print(f"Collection now contains {collection.count()} total chunk(s)")

    test_query = "How does Docker Compose handle container restarts?"
    results = query(collection, test_query, k=3)

    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])
