"""
Sub 1.1.4 — Comparison runner, refactored to use the shared
VectorDBAdapter interface (src/vector_db_adapters.py) instead of
per-DB wrapper functions. Also adds structured JSON output and basic
per-DB error handling (a single DB failing doesn't stop the others).

As of 1.2.6: chunking strategy/size/overlap and embedding provider/
model are read from AppConfig (config.yml) — tunable product behavior,
not deployment secrets. NOTE: this tool deliberately does NOT use
config.yml's vector_db field — it exists specifically to compare ALL
three DBs regardless of which one is configured as the active choice
elsewhere (rag_pipeline.py). Unlike the pipeline, this file keeps
using get_all_adapters(), not get_adapter().
"""

import json
import time
from pathlib import Path

import eai.registrations  # noqa: F401 — registers chunking strategies, embedding providers, loaders, vector DB adapters
from eai.chunking import Chunk, get_chunking_strategy
from eai.document_loaders import load_documents
from eai.embeddings import EmbeddingProvider, get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.vector_db_adapters import get_all_adapters

TEST_QUERY = "How does Docker Compose handle container restarts?"
TOP_K = 3
RESULTS_PATH = (
    Path(__file__).parent.parent.parent.parent / "notes" / "vector_db_comparison_results.json"
)


def run_comparison(
    dataset_dir: str | None = None,
    query_text: str = TEST_QUERY,
    k: int = TOP_K,
    embedder: EmbeddingProvider | None = None,
    config: AppConfig | None = None,
) -> dict:
    """
    Load and chunk the shared document set once, then run it through
    every registered adapter. A single adapter failing is caught and
    reported, not raised — the rest of the comparison still completes.

    `config` defaults to AppConfig.load() (config.yml) for chunking
    strategy/size/overlap. `embedder` independently defaults to
    config.embedding's resolution if not passed explicitly — same
    pattern as rag_pipeline.py, kept consistent across entry points.
    """
    if config is None:
        config = AppConfig.load()

    notes_dir = dataset_dir or str(Path(__file__).parent.parent.parent.parent / "notes")
    documents, ingestion_result = load_documents(notes_dir)
    assert documents, f"No documents loaded from {notes_dir}.\n{ingestion_result.summary()}"

    strategy = get_chunking_strategy(
        config.chunking.strategy,
        chunk_size=config.chunking.chunk_size,
        chunk_overlap=config.chunking.chunk_overlap,
    )
    chunks: list[Chunk] = []
    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.content, source_id=source_id))
    print(f"Loaded {len(documents)} document(s), {len(chunks)} chunk(s) via '{strategy.name}'\n")

    if embedder is None:
        embedder = get_embedding_provider_from_config(config)
    print(f"Using embedding provider '{embedder.name}' (dimension={embedder.dimension})\n")

    results = {
        "_meta": {
            "chunking_strategy": strategy.name,
            "embedding_provider": embedder.name,
            "embedding_dimension": embedder.dimension,
        }
    }
    for adapter in get_all_adapters(embedder):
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
    meta = results.get("_meta", {})
    print(f"\n{'=' * 60}")
    print(f"Comparison for query: {TEST_QUERY!r}")
    if meta:
        print(
            f"Strategy: {meta['chunking_strategy']}  "
            f"Provider: {meta['embedding_provider']} (dim={meta['embedding_dimension']})"
        )
    print(f"{'=' * 60}")

    for name, r in results.items():
        if name == "_meta":
            continue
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
