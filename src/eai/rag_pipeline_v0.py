"""
Sub 0.4.4 — rag_pipeline_v0: first tangible end-to-end checkpoint.

load -> chunk -> embed -> store -> retrieve, wired together in one
runnable script. No LLM generation yet — that's later Story 4 / Story 5
territory once MCP/orchestration comes in.

As of 1.2.6: chunking strategy/size/overlap, embedding provider/model,
and vector DB choice are all read from AppConfig (config.yml) — these
are tunable product behavior, not deployment secrets, so they live in
version-controlled config rather than .env/env vars. See
src/settings.py and notes/embeddings-chunking-overview.md.

The vector DB is now genuinely config-selectable (config.yml's
vector_db field) via the adapter registry (get_adapter), reversing
the earlier decision to hardcode ChromaAdapter — Story 1.1's "Chroma
is production" default is now just config.yml's *default value*,
not something baked into this file.
"""

from pathlib import Path

import eai.chunking_strategies  # noqa: F401 — registers chunking strategies
import eai.embedding_providers  # noqa: F401 — registers embedding providers
import eai.loaders  # noqa: F401 — registers document loaders
import eai.vector_store_adapters  # noqa: F401 — registers vector DB adapters
from eai.chunking import Chunk, get_chunking_strategy
from eai.document_loaders import load_documents
from eai.embeddings import EmbeddingProvider, get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.vector_db_adapters import get_adapter, reconcile_source_chunks


def run_pipeline(
    source_dir: str,
    test_query: str,
    embedder: EmbeddingProvider | None = None,
    config: AppConfig | None = None,
    k: int = 3,
) -> dict:
    """Run the full load -> chunk -> embed -> store -> retrieve pipeline.

    `config` defaults to AppConfig.load() (config.yml) if not passed
    explicitly — controls chunking strategy/size/overlap and which
    vector DB adapter is used. `embedder` independently defaults to
    config.embedding's resolution if not passed explicitly — kept as
    a separate override so callers (tests, the measurement script) can
    swap just the embedder without needing a whole different config.yml.

    Chunks are reconciled per source document (eai.vector_db_adapters.
    reconcile_source_chunks), not upserted as one flat batch — this is
    what makes editing a document safe: chunks orphaned by the edit
    (old content-hash IDs no longer present in the new chunk set) get
    deleted, not left stranded alongside the new ones (1.2.4).
    """
    if config is None:
        config = AppConfig.load()

    documents = load_documents(source_dir)
    print(f"Loaded {len(documents)} document(s) from {source_dir}")

    strategy = get_chunking_strategy(
        config.chunking.strategy,
        chunk_size=config.chunking.chunk_size,
        chunk_overlap=config.chunking.chunk_overlap,
    )

    if embedder is None:
        embedder = get_embedding_provider_from_config(config)
    print(f"Using embedding provider '{embedder.name}' (dimension={embedder.dimension})")

    adapter = get_adapter(config.vector_db, embedder)
    adapter.connect()
    print(f"Using vector DB adapter '{adapter.name}'")

    total_upserted = 0
    total_deleted = 0
    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        doc_chunks: list[Chunk] = strategy.chunk(doc.content, source_id=source_id)
        result = reconcile_source_chunks(adapter, source_id, doc_chunks)
        total_upserted += result["upserted"]
        total_deleted += result["deleted"]
        if result["deleted"]:
            print(
                f"  {source_id}: {result['upserted']} upserted, "
                f"{result['deleted']} orphaned chunk(s) removed"
            )

    print(
        f"Split via '{strategy.name}' strategy: {total_upserted} chunk(s) upserted"
        + (f", {total_deleted} orphaned chunk(s) cleaned up" if total_deleted else "")
    )

    results = adapter.query(test_query, k=k)
    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])

    return results


if __name__ == "__main__":
    notes_dir = str(Path(__file__).parent.parent.parent / "notes")
    run_pipeline(
        source_dir=notes_dir,
        test_query="How does Docker Compose handle container restarts?",
    )
