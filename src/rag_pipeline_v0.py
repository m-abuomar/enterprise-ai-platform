"""
Sub 0.4.4 — rag_pipeline_v0: first tangible end-to-end checkpoint.

load -> chunk -> embed -> store -> retrieve, wired together in one
runnable script. No LLM generation yet — that's later Story 4 / Story 5
territory once MCP/orchestration comes in.
"""

from pathlib import Path

from src.document_loader import chunk_documents, load_documents
from src.vector_store import get_client, get_or_create_collection, query, upsert_chunks


def run_pipeline(source_dir: str, test_query: str, k: int = 3) -> dict:
    """Run the full load -> chunk -> embed -> store -> retrieve pipeline."""
    documents = load_documents(source_dir)
    print(f"Loaded {len(documents)} document(s) from {source_dir}")

    chunks = chunk_documents(documents)
    print(f"Split into {len(chunks)} chunk(s)")

    client = get_client()
    collection = get_or_create_collection(client)

    n_indexed = upsert_chunks(collection, chunks)
    print(f"Indexed {n_indexed} chunk(s) (collection total: {collection.count()})")

    results = query(collection, test_query, k=k)
    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])

    return results


if __name__ == "__main__":
    notes_dir = str(Path(__file__).parent.parent / "notes")
    run_pipeline(
        source_dir=notes_dir,
        test_query="How does Docker Compose handle container restarts?",
    )
