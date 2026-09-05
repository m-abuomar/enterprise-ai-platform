"""
Sub 1.1.3 (Build, continued) — Comparison runner: indexes and queries the
same document set across Chroma, Qdrant, and pgvector, capturing timing
and results for each so they can be compared side by side.

Reuses each DB's existing connect/upsert/query functions
(src/vector_store.py, src/vector_store_qdrant.py, src/vector_store_pgvector.py)
rather than duplicating logic — this script is purely orchestration + timing.
"""

import time
from pathlib import Path

from src import vector_store as chroma_store
from src import vector_store_pgvector as pgvector_store
from src import vector_store_qdrant as qdrant_store
from src.document_loader import chunk_documents, get_embedding_model, load_documents

TEST_QUERY = "How does Docker Compose handle container restarts?"
TOP_K = 3


def _run_chroma(chunks):
    client = chroma_store.get_client()
    collection = chroma_store.get_or_create_collection(client)

    t0 = time.perf_counter()
    chroma_store.upsert_chunks(collection, chunks)
    insert_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    raw = chroma_store.query(collection, TEST_QUERY, k=TOP_K)
    query_ms = (time.perf_counter() - t0) * 1000

    results = list(zip(raw["documents"][0], raw["metadatas"][0], raw["distances"][0]))
    return insert_ms, query_ms, results


def _run_qdrant(chunks):
    client = qdrant_store.get_client()
    collection_name = qdrant_store.get_or_create_collection(client)

    t0 = time.perf_counter()
    qdrant_store.upsert_chunks(collection_name, chunks, client=client)
    insert_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    raw = qdrant_store.query(collection_name, TEST_QUERY, k=TOP_K, client=client)
    query_ms = (time.perf_counter() - t0) * 1000

    results = list(zip(raw["documents"][0], raw["metadatas"][0], raw["distances"][0]))
    return insert_ms, query_ms, results


def _run_pgvector(chunks):
    conn = pgvector_store.get_client()
    table_name = pgvector_store.get_or_create_collection(conn)

    t0 = time.perf_counter()
    pgvector_store.upsert_chunks(table_name, chunks, conn=conn)
    insert_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    raw = pgvector_store.query(table_name, TEST_QUERY, k=TOP_K, conn=conn)
    query_ms = (time.perf_counter() - t0) * 1000

    results = list(zip(raw["documents"][0], raw["metadatas"][0], raw["distances"][0]))
    return insert_ms, query_ms, results


RUNNERS = {
    "chroma": _run_chroma,
    "qdrant": _run_qdrant,
    "pgvector": _run_pgvector,
}


def run_comparison() -> dict:
    """
    Load and chunk the shared document set once, then run it through all
    three DBs. A single DB failing doesn't stop the others — the error is
    captured and reported instead (see notes/vector-databases-overview.md
    Known Limitations once documented in Test/Review).
    """
    notes_dir = Path(__file__).parent.parent / "notes"
    documents = load_documents(str(notes_dir))
    chunks = chunk_documents(documents)
    print(f"Loaded {len(documents)} document(s), {len(chunks)} chunk(s)\n")

    # Pre-warm the embedding model before timing starts — otherwise
    # whichever DB runs first absorbs the one-time model-load cost in
    # its insert timing, making cross-DB comparisons unfair.
    print("Pre-warming embedding model...")
    get_embedding_model()
    print("Model ready.\n")

    results = {}
    for name, runner in RUNNERS.items():
        print(f"Running {name}...")
        try:
            insert_ms, query_ms, top_results = runner(chunks)
            results[name] = {
                "status": "ok",
                "insert_time_ms": insert_ms,
                "query_time_ms": query_ms,
                "top_results": top_results,
            }
        except Exception as e:
            print(f"  {name} FAILED: {e}")
            results[name] = {"status": "error", "error": str(e)}

    return results


def print_report(results: dict) -> None:
    print(f"\n{'=' * 60}")
    print(f"Comparison for query: {TEST_QUERY!r}")
    print(f"{'=' * 60}")

    for name, r in results.items():
        print(f"\n--- {name} ---")
        if r["status"] == "error":
            print(f"  FAILED: {r['error']}")
            continue

        print(f"  insert: {r['insert_time_ms']:.1f}ms  query: {r['query_time_ms']:.1f}ms")
        for i, (doc, meta, dist) in enumerate(r["top_results"]):
            source = meta.get("source", "unknown")
            print(f"  [{i}] (distance={dist:.4f}, source={source}) {doc[:80]}...")


if __name__ == "__main__":
    results = run_comparison()
    print_report(results)
