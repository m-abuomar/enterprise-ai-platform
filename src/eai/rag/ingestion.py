"""The ingestion side of the RAG pipeline: load -> chunk -> embed -> store -> retrieve.

run_pipeline() indexes a folder and runs one sample retrieval. Answering a question with the
LLM is in eai.rag.query. (Both were eai.rag.pipeline until Story 2.6.7.)

Chunking strategy, embedding provider and vector DB are read from AppConfig (config.yml):
they are product behaviour, not deployment secrets. Each can also be passed in directly.

Every file goes through its registered format loader, chunks are reconciled per source, and
chunks of files deleted from disk since the last run are removed. See
notes/rag-v1-ingestion-overview.md and notes/embeddings-chunking-overview.md.
"""

from eai.chunking.base import ChunkingStrategy, get_chunking_strategy_from_config
from eai.chunking.chunk import Chunk
from eai.embeddings.base import EmbeddingProvider, get_embedding_provider_from_config
from eai.loaders.folder import load_documents
from eai.repo_paths import NOTES_DIR
from eai.settings import DEFAULT_TOP_K, AppConfig
from eai.vector_db.base import VectorDBAdapter, get_adapter_from_config
from eai.vector_db.reconcile import reconcile_source_chunks


def _reconcile_documents(
    adapter: VectorDBAdapter, strategy: ChunkingStrategy, documents: list
) -> tuple[int, int, set[str]]:
    """Chunk and reconcile each document; returns (upserted, deleted, sources seen)."""
    total_upserted = 0
    total_deleted = 0
    seen_sources: set[str] = set()

    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        seen_sources.add(source_id)
        doc_chunks: list[Chunk] = strategy.chunk(
            doc.content, source_id=source_id, metadata=doc.metadata
        )
        result = reconcile_source_chunks(adapter, source_id, doc_chunks)
        total_upserted += result["upserted"]
        total_deleted += result["deleted"]
        if result["deleted"]:
            print(
                f"  {source_id}: {result['upserted']} upserted, "
                f"{result['deleted']} orphaned chunk(s) removed"
            )

    return total_upserted, total_deleted, seen_sources


def _remove_deleted_sources(adapter: VectorDBAdapter, seen_sources: set[str]) -> int:
    """Remove chunks of sources indexed earlier but no longer on disk; returns the count."""
    known_sources = adapter.get_all_known_sources()
    removed_sources = known_sources - seen_sources
    total_removed_source_chunks = 0
    for stale_source in removed_sources:
        stale_ids = adapter.get_ids_for_source(stale_source)
        if not stale_ids:
            continue
        adapter.delete(stale_ids)
        total_removed_source_chunks += len(stale_ids)
        print(
            f"  {stale_source}: source no longer on disk, removed "
            f"{len(stale_ids)} orphaned chunk(s)"
        )
    return total_removed_source_chunks


def _print_ingestion_summary(
    strategy_name: str, upserted: int, deleted: int, removed_source_chunks: int
) -> None:
    print(
        f"Split via '{strategy_name}' strategy: {upserted} chunk(s) upserted"
        + (f", {deleted} orphaned chunk(s) cleaned up" if deleted else "")
        + (
            f", {removed_source_chunks} chunk(s) removed for deleted sources"
            if removed_source_chunks
            else ""
        )
    )


def _print_query_results(query: str, results: dict) -> None:
    print(f"\nQuery: {query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])


def run_pipeline(
    source_dir: str,
    test_query: str,
    embedder: EmbeddingProvider | None = None,
    strategy: ChunkingStrategy | None = None,
    adapter: VectorDBAdapter | None = None,
    config: AppConfig | None = None,
    k: int = DEFAULT_TOP_K,
) -> dict:
    """Run the full load -> chunk -> embed -> store -> retrieve pipeline.

    `config` defaults to AppConfig.load() (config.yml) if not passed
    explicitly — controls chunking strategy/size/overlap and which
    vector DB adapter is used. `embedder` independently defaults to
    config.embedding's resolution if not passed explicitly — kept as
    a separate override so callers (tests, the measurement script) can
    swap just the embedder without needing a whole different config.yml.

    `strategy` and `adapter` follow the same override pattern as
    `embedder` — default to config-driven resolution if not passed,
    but callers (tests especially) can supply a fake/mock directly
    without needing to monkeypatch get_chunking_strategy_from_config()/
    get_adapter_from_config() (1.3.6 — previously only embedder had this).

    Chunks are reconciled per source document (eai.vector_db.reconcile.
    reconcile_source_chunks), not upserted as one flat batch — this is
    what makes editing a document safe: chunks orphaned by the edit
    (old content-hash IDs no longer present in the new chunk set) get
    deleted, not left stranded alongside the new ones (1.2.4).

    As of 1.3.4: sources present in the vector DB but no longer found
    on disk during this run also get their chunks removed, closing the
    "deleted source file" gap reconcile_source_chunks() alone doesn't
    cover (it only reconciles sources it's explicitly handed).
    """
    if config is None:
        config = AppConfig.load()

    documents, ingestion_result = load_documents(source_dir)
    print(ingestion_result.summary())

    if strategy is None:
        strategy = get_chunking_strategy_from_config(config)
    print(f"Using chunking strategy '{strategy.name}'")

    if embedder is None:
        embedder = get_embedding_provider_from_config(config)
    print(f"Using embedding provider '{embedder.name}' (dimension={embedder.dimension})")

    if adapter is None:
        adapter = get_adapter_from_config(config, embedder)
    adapter.connect()
    print(f"Using vector DB adapter '{adapter.name}'")

    total_upserted, total_deleted, seen_sources = _reconcile_documents(adapter, strategy, documents)
    total_removed_source_chunks = _remove_deleted_sources(adapter, seen_sources)
    _print_ingestion_summary(
        strategy.name, total_upserted, total_deleted, total_removed_source_chunks
    )

    results = adapter.query(test_query, k=k)
    _print_query_results(test_query, results)

    return results


if __name__ == "__main__":
    notes_dir = str(NOTES_DIR)
    run_pipeline(
        source_dir=notes_dir,
        test_query="How does Docker Compose handle container restarts?",
    )
