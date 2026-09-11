"""
Sub 0.4.4 — Vector storage + retrieval, extending load (document_loader.py)
-> chunk -> embed with store -> retrieve, completing the RAG loop.

Connects to the Chroma service set up in 0.4.2.

As of 1.2.3:
- Chunk IDs are content-hash-derived (src.chunking.make_chunk_id via
  the Chunk dataclass), not index-based. Fixes the stale-duplicate-chunk
  issue flagged in Story 1.1.4 — same content re-indexed produces the
  same ID (safe upsert); changed content produces a different ID.

  MIGRATION NOTE: existing collections indexed under the old
  {filename_hash}_{chunk_index} scheme will NOT be overwritten by the
  new content-hash IDs — they're structurally different strings. Use
  `python -m src.vector_store --reset` once to clear the collection
  before re-indexing with the new scheme.

- Embedding is via an explicit EmbeddingProvider (src/embeddings.py),
  passed in by the caller rather than imported and called internally.
  Indexing and querying MUST use the same provider (same model, same
  dimension) — passing mismatched providers will fail or return
  meaningless similarity scores. See notes/embeddings-chunking-overview.md
  for the dimensionality mismatch this was designed around.
"""

import os

import chromadb

from src.chunking import Chunk
from src.embeddings import EmbeddingProvider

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


def upsert_chunks(
    collection,
    chunks: list[Chunk],
    embedder: EmbeddingProvider,
) -> int:
    """
    Embed and upsert chunks into the collection.

    Idempotent: chunk.id is content-hash-derived (src.chunking.make_chunk_id),
    so re-running on unchanged content overwrites the same entries rather
    than duplicating them. If a source document is edited, its chunks get
    new IDs (content hash changes) — the old, now-orphaned IDs are NOT
    cleaned up here; that's deferred to 1.2.4.
    """
    if not chunks:
        return 0

    texts = [c.text for c in chunks]
    embeddings = embedder.embed(texts)

    ids = [c.id for c in chunks]
    metadatas = [
        {"source": c.source_id, "chunk_index": c.chunk_index, **c.metadata} for c in chunks
    ]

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
    embedder: EmbeddingProvider,
    k: int = 3,
) -> dict:
    """
    Embed a query and retrieve the top-k nearest chunks.

    `embedder` must be the SAME provider used to index the collection
    being queried — passed explicitly by the caller, not resolved
    internally, so there's no risk of it silently drifting from
    whatever provider indexing used.
    """
    query_embedding = embedder.embed([query_text])

    return collection.query(
        query_embeddings=query_embedding,
        n_results=k,
    )


if __name__ == "__main__":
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
    print(f"Using embedding provider '{embedder.name}' (dimension={embedder.dimension})")

    client = get_client()
    collection = get_or_create_collection(client)

    n_indexed = upsert_chunks(collection, chunks, embedder)
    print(f"Indexed {n_indexed} chunk(s) into '{collection.name}'")
    print(f"Collection now contains {collection.count()} total chunk(s)")

    test_query = "How does Docker Compose handle container restarts?"
    results = query(collection, test_query, embedder, k=3)

    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])
