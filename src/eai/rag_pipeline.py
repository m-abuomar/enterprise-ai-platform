"""
Sub 0.4.4 — rag_pipeline: first tangible end-to-end checkpoint.
(Named rag_pipeline_v0.py through Story 1.3.5; renamed in 1.3.6 —
see notes/rag-v1-ingestion-overview.md.)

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

As of 1.3.4: load_documents() dispatches every file through its
registered format loader (PDF/DOCX/Markdown/TXT via
eai.loaders.base.get_loader_for_path) rather than a .md-only raw
text shim, and returns an IngestionResult alongside the loaded
documents so per-file errors/skips are visible, not silent. This run
also detects and cleans up chunks for source files that were deleted
from disk since the last run (adapter.get_all_known_sources()), closing
the gap flagged in 1.3.1 against reconcile_source_chunks()'s original
scope (which only ever reconciled sources it was explicitly told to
re-ingest). Chunking strategy is resolved via
get_chunking_strategy_from_config(config), mirroring the embedder's
existing config-first resolution.

As of 1.5.3/1.5.4: answer_question() supports four retrieval modes
(vector | keyword | hybrid | all) via config.retrieval.mode, plus
optional cross-encoder reranking via config.reranker.enabled — either
can be overridden per-call. mode="all" bypasses vector/BM25 scoring
entirely and REQUIRES reranking (raises ValueError otherwise). Modes
other than vector are Chroma-only for v1 (see
VectorDBAdapter.get_all_chunks()'s docstring); Qdrant/pgvector raise
NotImplementedError if requested. 1.5.2's lab notebook found hybrid
search alone inconclusive against Story 1.4's primacy-bias limitation
(rank comparison only); 1.5.3/1.5.4 corrected this — tested through
the real pipeline, both hybrid search and reranking (independently)
fix the actual generation-time failure. See
notes/advanced-chunking-hybrid-search-overview.md.

Preserves 1.5.3's lazy-config contract
(test_answer_question_explicit_args_override_config): passing k,
doc_type, AND mode explicitly skips AppConfig.load() entirely.
mode=None (the default) is config-driven, resolved from
config.retrieval.mode — same pattern as k/doc_type. use_reranker=None
resolves from config.reranker.enabled UNLESS k, doc_type, and mode
were all passed explicitly, in which case it defaults to False
without consulting config, to keep that fully-explicit case free
of any config load.
"""

from pathlib import Path

import eai.registrations  # noqa: F401 — registers chunking strategies, embedding providers, loaders, vector DB adapters
from eai.chunking.base import Chunk, ChunkingStrategy, get_chunking_strategy_from_config
from eai.embeddings.base import EmbeddingProvider, get_embedding_provider_from_config
from eai.llm.base import LLMProvider
from eai.loaders.base import load_documents
from eai.repo_root import find_repo_root
from eai.retrieval.hybrid import reciprocal_rank_fusion
from eai.retrieval.keyword import KeywordSearchIndex
from eai.retrieval.reranking import rerank
from eai.settings import AppConfig, RerankerConfig, RetrievalMode
from eai.vector_db.base import VectorDBAdapter, get_adapter, reconcile_source_chunks

NOTES_DIR = find_repo_root(Path(__file__)) / "notes"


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
    k: int = 3,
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
    get_adapter() (1.3.6 — previously only embedder had this).

    Chunks are reconciled per source document (eai.vector_db.base.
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
        adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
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


def _resolve_candidates(
    adapter: VectorDBAdapter,
    question: str,
    mode: RetrievalMode,
    doc_type: str | None,
    k: int,
    use_reranker: bool,
    candidate_depth: int,
    rrf_k: int,
) -> list[Chunk]:
    """Returns candidate Chunk objects, best-first, per the requested
    mode. Only over-fetches beyond k when something downstream needs a
    wider pool than the final k — fusion (keyword/hybrid) always does;
    vector alone only does when reranking will narrow it back down.
    mode="all" ignores k/depth entirely and returns every chunk,
    relying on the caller's reranker to select from that.
    """
    fetch_k = candidate_depth if (use_reranker or mode != RetrievalMode.VECTOR) else k

    if mode == RetrievalMode.VECTOR:
        result = adapter.query(question, k=fetch_k, doc_type=doc_type)
        return [
            Chunk(
                id=cid,
                text=doc,
                source_id=meta.get("source", ""),
                chunk_index=meta.get("chunk_index", 0),
                metadata={k2: v for k2, v in meta.items() if k2 not in ("source", "chunk_index")},
            )
            for cid, doc, meta in zip(
                result["ids"][0], result["documents"][0], result["metadatas"][0]
            )
        ]

    chunk_universe = adapter.get_all_chunks(doc_type=doc_type)
    id_to_chunk = {c.id: c for c in chunk_universe}

    if mode == RetrievalMode.KEYWORD:
        ids = KeywordSearchIndex(chunk_universe).rank(question, n=fetch_k)
    elif mode == RetrievalMode.HYBRID:
        vector_result = adapter.query(question, k=fetch_k, doc_type=doc_type)
        bm25_ids = KeywordSearchIndex(chunk_universe).rank(question, n=fetch_k)
        ids = reciprocal_rank_fusion([vector_result["ids"][0], bm25_ids], k=rrf_k, n=fetch_k)
    elif mode == RetrievalMode.ALL:
        ids = [c.id for c in chunk_universe]
    else:
        raise ValueError(f"Unknown retrieval mode: {mode}")

    return [id_to_chunk[cid] for cid in ids if cid in id_to_chunk]


def answer_question(
    adapter: VectorDBAdapter,
    llm_provider: LLMProvider,
    question: str,
    k: int | None = None,
    doc_type: str | None = None,
    mode: RetrievalMode | str | None = None,
    use_reranker: bool | None = None,
    config: AppConfig | None = None,
) -> dict:
    """As of 1.5.4: mode selects candidate generation (vector | keyword
    | hybrid | all); use_reranker optionally reranks any mode's
    candidates. mode="all" bypasses scoring entirely and REQUIRES
    reranking (raises ValueError otherwise).

    Preserves 1.5.3's lazy-config contract
    (test_answer_question_explicit_args_override_config): passing k,
    doc_type, AND mode explicitly skips AppConfig.load() entirely.
    mode=None (the default) is config-driven, resolved from
    config.retrieval.mode — same pattern as k/doc_type. use_reranker=None
    resolves from config.reranker.enabled UNLESS k, doc_type, and mode
    were all passed explicitly, in which case it defaults to False
    without consulting config, to keep that fully-explicit case free
    of any config load.
    """
    needs_config = k is None or doc_type is None or mode is None
    if needs_config and config is None:
        config = AppConfig.load()

    k = k if k is not None else config.retrieval.top_k
    doc_type = doc_type if doc_type is not None else config.retrieval.doc_type
    mode = (
        RetrievalMode(mode)
        if mode is not None
        else (config.retrieval.mode if config is not None else RetrievalMode.VECTOR)
    )

    if use_reranker is None:
        use_reranker = config.reranker.enabled if config is not None else False

    if mode == RetrievalMode.ALL and not use_reranker:
        raise ValueError(
            "retrieval mode 'all' bypasses vector/keyword scoring entirely and "
            "relies on the reranker to select relevant chunks — pass "
            "use_reranker=True (or set reranker.enabled: true in config.yml), "
            "or choose a scored mode (vector/keyword/hybrid) instead."
        )

    candidate_depth = config.hybrid_search.candidate_depth if config is not None else k
    rrf_k = config.hybrid_search.rrf_k if config is not None else 60

    candidates = _resolve_candidates(
        adapter, question, mode, doc_type, k, use_reranker, candidate_depth, rrf_k
    )

    if use_reranker:
        reranker_cfg = config.reranker if config is not None else RerankerConfig()
        candidates = rerank(question, candidates, reranker_cfg.model_name, top_n=k)
    else:
        candidates = candidates[:k]

    documents = [c.text for c in candidates]
    metadatas = [
        {"source": c.source_id, "chunk_index": c.chunk_index, **c.metadata} for c in candidates
    ]

    answer = llm_provider.answer_from_context(
        question, documents, metadatas, prompt=config.llm.prompt if config is not None else None
    )
    return {
        "answer": answer,
        "sources": [m["source"] for m in metadatas],
        "contexts": documents,  # chunk texts, same order as "sources" (1.6.3)
    }


if __name__ == "__main__":
    notes_dir = str(NOTES_DIR)
    run_pipeline(
        source_dir=notes_dir,
        test_query="How does Docker Compose handle container restarts?",
    )
