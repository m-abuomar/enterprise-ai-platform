"""
Sub 1.1.4 — Comparison runner, refactored to use the shared
VectorDBAdapter interface (src/vector_db_adapters.py) instead of
per-DB wrapper functions. Also adds structured JSON output and basic
per-DB error handling (a single DB failing doesn't stop the others).
"""

import json
import time
from pathlib import Path

from src.document_loader import chunk_documents, get_embedding_model, load_documents
from src.vector_db_adapters import get_all_adapters

TEST_QUERY = "How does Docker Compose handle container restarts?"
TOP_K = 3
RESULTS_PATH = Path(__file__).parent.parent / "notes" / "vector_db_comparison_results.json"


def run_comparison(
    dataset_dir: str | None = None, query_text: str = TEST_QUERY, k: int = TOP_K
) -> dict:
    """
    Load and chunk the shared document set once, then run it through
    every registered adapter. A single adapter failing is caught and
    reported, not raised — the rest of the comparison still completes.
    """
    notes_dir = dataset_dir or str(Path(__file__).parent.parent / "notes")
    documents = load_documents(notes_dir)
    chunks = chunk_documents(documents)
    print(f"Loaded {len(documents)} document(s), {len(chunks)} chunk(s)\n")

    print("Pre-warming embedding model...")
    get_embedding_model()
    print("Model ready.\n")

    results = {}
    for adapter in get_all_adapters():
        print(f"Running {adapter.name}...")
        try:
            adapter.connect()
            adapter.reset()  # start from a clean slate each comparison run

            t0 = time.perf_counter()
            adapter.upsert(chunks)
            insert_ms = (time.perf_counter() - t0) * 1000

            t0 = time.perf_counter()
            raw = adapter.query(query_text, k=k)
            query_ms = (time.perf_counter() - t0) * 1000

            top_results = list(zip(raw["documents"][0], raw["metadatas"][0], raw["distances"][0]))
            results[adapter.name] = {
                "status": "ok",
                "insert_time_ms": round(insert_ms, 1),
                "query_time_ms": round(query_ms, 1),
                "top_results": [
                    {"text": doc[:200], "source": meta.get("source", "unknown"), "distance": dist}
                    for doc, meta, dist in top_results
                ],
            }
        except Exception as e:
            print(f"  {adapter.name} FAILED: {e}")
            results[adapter.name] = {"status": "error", "error": str(e)}

    return results


def save_results(results: dict, path: Path = RESULTS_PATH) -> None:
    with open(path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {path}")


def print_report(results: dict) -> None:
    print(f"\n{'=' * 60}")
    print(f"Comparison for query: {TEST_QUERY!r}")
    print(f"{'=' * 60}")

    for name, r in results.items():
        print(f"\n--- {name} ---")
        if r["status"] == "error":
            print(f"  FAILED: {r['error']}")
            continue

        print(f"  insert: {r['insert_time_ms']}ms  query: {r['query_time_ms']}ms")
        for i, res in enumerate(r["top_results"]):
            print(
                f"  [{i}] (distance={res['distance']:.4f}, "
                f"source={res['source']}) {res['text'][:80]}..."
            )


if __name__ == "__main__":
    results = run_comparison()
    print_report(results)
    save_results(results)
