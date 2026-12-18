"""
One-off measurement script for Story 1.2.5's two remaining items:

1. Retrieval-quality comparison across chunking strategies (recursive vs
   token) — does strategy choice measurably change what gets retrieved?
2. Batching performance: real numbers for batched vs unbatched embedding
   calls, now that 1.2.4 made Ollama's batching genuine rather than a
   loop-based workaround.

Not a pytest test — this is a measurement run, logged into
notes/embeddings-chunking-overview.md afterward, not something that
needs to pass/fail on every CI run.

Uses dedicated test collections (strategy_compare_recursive,
strategy_compare_token) — doesn't touch production capstone_docs.

Run from inside the Dev Container: python -m eai.scripts.measure_chunking_and_batching
"""

import time

import eai.registrations  # noqa: F401 — registers chunking strategies, embedding providers, loaders, vector DB adapters
from eai.chunking.base import Chunk, get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.loaders.base import load_documents
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter

QUERIES = [
    "How does Docker Compose handle container restarts?",
    "What is the difference between supervised and unsupervised learning?",
    "Why does RAG exist if we cannot retrain an LLM?",
]

# chunk_size/overlap are NOT directly comparable across strategies —
# recursive counts characters, token counts tokens (~4 chars/token on
# average in English). Using the same numeric value for both (as an
# earlier version of this script did) makes token's chunks ~4x larger
# than recursive's, confounding the comparison with a granularity
# difference rather than isolating strategy choice. Scaling by ~4
# targets roughly equivalent chunk granularity instead.
STRATEGY_CONFIGS = {
    "recursive": {"chunk_size": 500, "chunk_overlap": 50},
    "token": {"chunk_size": 125, "chunk_overlap": 12},  # ~500 chars / ~4 chars-per-token
}


def compare_strategies():
    embedder = get_embedding_provider_from_config(AppConfig.load())
    documents, ingestion_result = load_documents("notes")
    assert documents, f"No documents loaded from 'notes'.\n{ingestion_result.summary()}"
    print(ingestion_result.summary())
    print(f"Using embedding provider '{embedder.name}' (dimension={embedder.dimension})")

    for strategy_name in ["recursive", "token"]:
        config = STRATEGY_CONFIGS[strategy_name]
        strategy = get_chunking_strategy(strategy_name, **config)
        chunks: list[Chunk] = []
        for doc in documents:
            source_id = doc.metadata.get("source", "unknown")
            chunks.extend(strategy.chunk(doc.content, source_id=source_id))

        adapter = ChromaAdapter(embedder, collection_name=f"strategy_compare_{strategy_name}")
        adapter.connect()
        adapter.reset()
        adapter.upsert(chunks)

        print(f"\n=== Strategy: {strategy_name} ({len(chunks)} chunks, config={config}) ===")
        for q in QUERIES:
            result = adapter.query(q, k=1)
            top_doc = result["documents"][0][0][:100]
            top_dist = result["distances"][0][0]
            top_source = result["metadatas"][0][0].get("source", "?")
            print(f"  Q: {q!r}")
            print(f"    -> (dist={top_dist:.4f}, source={top_source}) {top_doc!r}")


def measure_batching():
    embedder = get_embedding_provider_from_config(AppConfig.load())
    documents, ingestion_result = load_documents("notes")
    assert documents, f"No documents loaded from 'notes'.\n{ingestion_result.summary()}"
    print(ingestion_result.summary())
    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    chunks: list[Chunk] = []
    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.content, source_id=source_id))
    texts = [c.text for c in chunks]

    print(f"\n=== Batching performance ({len(texts)} chunks, provider={embedder.name}) ===")

    t0 = time.perf_counter()
    embedder.embed(texts)
    batched_ms = (time.perf_counter() - t0) * 1000
    print(f"  Batched (single embed() call):   {batched_ms:.1f} ms")

    t0 = time.perf_counter()
    for t in texts:
        embedder.embed_one(t)
    unbatched_ms = (time.perf_counter() - t0) * 1000
    print(f"  Unbatched (embed_one() looped):  {unbatched_ms:.1f} ms")

    speedup = unbatched_ms / batched_ms if batched_ms else float("inf")
    print(f"  Speedup: {speedup:.1f}x")


if __name__ == "__main__":
    compare_strategies()
    measure_batching()
