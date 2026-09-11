"""
Sub 0.4.4 — rag_pipeline_v0: first tangible end-to-end checkpoint.

load -> chunk -> embed -> store -> retrieve, wired together in one
runnable script. No LLM generation yet — that's later Story 4 / Story 5
territory once MCP/orchestration comes in.

As of 1.2.3: chunking and embedding go through src/chunking.py and
src/embeddings.py (config-selectable strategy/provider) rather than
document_loader.py's removed chunk_documents(). See
notes/embeddings-chunking-overview.md.

Storage goes through ChromaAdapter (src/vector_store_adapters/chroma.py)
rather than calling vector_store.py's functions directly — consistent
with the adapter interface used elsewhere. Deliberately still hardcoded
to Chroma, not config-selectable: Story 1.1 decided Chroma is the
production backing store, Qdrant/pgvector are comparison-only
(vector_db_comparison.py). Making the pipeline's vector DB itself
config-selectable (VECTOR_DB=... via get_adapter()) would reverse that
decision — considered out of scope for 1.2.3, a candidate for 1.2.6 if
still wanted then.
"""

import os
from pathlib import Path

import src.chunking_strategies  # noqa: F401 — registers chunking strategies
import src.embedding_providers  # noqa: F401 — registers embedding providers
import src.vector_store_adapters  # noqa: F401 — registers vector DB adapters
from src.chunking import Chunk, get_chunking_strategy
from src.document_loader import load_documents
from src.embeddings import EmbeddingProvider, get_embedding_provider
from src.vector_store_adapters.chroma import ChromaAdapter


def run_pipeline(
    source_dir: str,
    test_query: str,
    embedder: EmbeddingProvider | None = None,
    k: int = 3,
) -> dict:
    """Run the full load -> chunk -> embed -> store -> retrieve pipeline.

    `embedder` defaults to config (EMBEDDING_PROVIDER/EMBEDDING_MODEL_NAME)
    if not passed explicitly — same resolution used across every other
    entry point (vector_store.py, vector_db_comparison.py), kept
    consistent so a pipeline run and a direct vector_store run behave
    the same way unless the caller deliberately overrides it.
    """
    documents = load_documents(source_dir)
    print(f"Loaded {len(documents)} document(s) from {source_dir}")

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

    if embedder is None:
        embedder = get_embedding_provider(
            os.environ.get("EMBEDDING_PROVIDER", "sentence_transformers"),
            model_name=os.environ.get("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2"),
        )
    print(f"Using embedding provider '{embedder.name}' (dimension={embedder.dimension})")

    adapter = ChromaAdapter(embedder)
    adapter.connect()

    n_indexed = adapter.upsert(chunks)
    print(f"Indexed {n_indexed} chunk(s)")

    results = adapter.query(test_query, k=k)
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
