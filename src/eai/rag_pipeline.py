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
eai.document_loaders.get_loader_for_path) rather than a .md-only raw
text shim, and returns an IngestionResult alongside the loaded
documents so per-file errors/skips are visible, not silent. This run
also detects and cleans up chunks for source files that were deleted
from disk since the last run (adapter.get_all_known_sources()), closing
the gap flagged in 1.3.1 against reconcile_source_chunks()'s original
scope (which only ever reconciled sources it was explicitly told to
re-ingest). Chunking strategy is resolved via
get_chunking_strategy_from_config(config), mirroring the embedder's
existing config-first resolution.

As of 1.5.3: answer_question() supports an opt-in hybrid retrieval
path (BM25 + vector, fused via RRF) alongside the existing pure-vector
path, which is unchanged. Hybrid requires both use_hybrid=True at the
call site AND config.hybrid_search.enabled — see HybridSearchConfig
in settings.py and config.yml. Hybrid search is Chroma-only for v1
(see VectorDBAdapter.get_all_chunks()'s docstring); Qdrant/pgvector
raise NotImplementedError if hybrid is requested against them. 1.5.2's
lab found hybrid search does NOT resolve the primacy-bias limitation
noted in config.yml's retrieval.top_k comment — see
notes/advanced-chunking-hybrid-search-overview.md.
"""

import eai.registrations  # noqa: F401 — registers chunking strategies, embedding providers, loaders, vector DB adapters
from eai.chunking import Chunk, ChunkingStrategy, get_chunking_strategy_from_config
from eai.document_loaders import load_documents
from eai.embeddings import EmbeddingProvider, get_embedding_provider_from_config
from eai.hybrid_retrieval import reciprocal_rank_fusion
from eai.keyword_search import KeywordSearchIndex
from eai.llm_providers import LLMProvider
from eai.prompts import build_grounded_prompt
from eai.settings import AppConfig
from eai.vector_db_adapters import VectorDBAdapter, get_adapter, reconcile_source_chunks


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

    Chunks are reconciled per source document (eai.vector_db_adapters.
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
        adapter = get_adapter(config.vector_db, embedder)
    adapter.connect()
    print(f"Using vector DB adapter '{adapter.name}'")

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

    # Orphan cleanup: sources previously indexed but no longer found on disk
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

    print(
        f"Split via '{strategy.name}' strategy: {total_upserted} chunk(s) upserted"
        + (f", {total_deleted} orphaned chunk(s) cleaned up" if total_deleted else "")
        + (
            f", {total_removed_source_chunks} chunk(s) removed for deleted sources"
            if total_removed_source_chunks
            else ""
        )
    )

    results = adapter.query(test_query, k=k)
    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])

    return results


def _hybrid_retrieve(
    adapter: VectorDBAdapter,
    question: str,
    k: int,
    doc_type: str | None,
    config: AppConfig,
) -> tuple[list[str], list[dict]]:
    """Returns (documents, metadatas) for the top-k fused results, in
    the same shape adapter.query() returns them (list of text, list
    of metadata dicts each carrying a "source" key) — so callers don't
    need to branch on which retrieval path was used.

    Rebuilds the BM25 index from scratch on every call — fine at this
    corpus size (1.5.2 lab: <100 chunks); revisit (cache the index,
    invalidate on ingestion) if this gets slow at a larger corpus.
    """
    depth = config.hybrid_search.candidate_depth

    # Hybrid search requires get_all_chunks(), which is Chroma-only for
    # v1 (see VectorDBAdapter.get_all_chunks() docstring) — Qdrant/
    # pgvector raise NotImplementedError here rather than silently no-op.
    chunk_universe = adapter.get_all_chunks(doc_type=doc_type)
    id_to_chunk = {c.id: c for c in chunk_universe}

    keyword_index = KeywordSearchIndex(chunk_universe)
    bm25_ids = keyword_index.rank(question, n=depth)

    vector_result = adapter.query(question, k=depth, doc_type=doc_type)
    vector_ids = vector_result["ids"][0]

    fused_ids = reciprocal_rank_fusion([vector_ids, bm25_ids], k=config.hybrid_search.rrf_k, n=k)

    documents = [id_to_chunk[cid].text for cid in fused_ids if cid in id_to_chunk]
    metadatas = [
        {
            "source": id_to_chunk[cid].source_id,
            "chunk_index": id_to_chunk[cid].chunk_index,
            **id_to_chunk[cid].metadata,
        }
        for cid in fused_ids
        if cid in id_to_chunk
    ]
    return documents, metadatas


def answer_question(
    adapter: VectorDBAdapter,
    llm_provider: LLMProvider,
    question: str,
    k: int | None = None,
    doc_type: str | None = None,
    config: AppConfig | None = None,
    use_hybrid: bool = False,
) -> dict:
    """As of 1.5.3: use_hybrid=True switches to BM25+vector fusion
    (RRF) instead of pure-vector retrieval — but only if
    config.hybrid_search.enabled is ALSO true (a double gate: a
    per-call opt-in plus a global kill-switch). The existing
    pure-vector path below is unchanged when either is false, which
    is the default.

    config is only loaded lazily when actually needed — either
    because k/doc_type weren't both supplied, or because use_hybrid
    requires reading config.hybrid_search.enabled. A caller passing
    k, doc_type, and leaving use_hybrid at its default never triggers
    AppConfig.load() at all (tested contract, test_rag_pipeline.py::
    test_answer_question_explicit_args_override_config).
    """
    if k is None or doc_type is None:
        if config is None:
            config = AppConfig.load()
        k = k if k is not None else config.retrieval.top_k
        doc_type = doc_type if doc_type is not None else config.retrieval.doc_type

    hybrid_enabled = False
    if use_hybrid:
        if config is None:
            config = AppConfig.load()
        hybrid_enabled = config.hybrid_search.enabled

    if hybrid_enabled:
        documents, metadatas = _hybrid_retrieve(adapter, question, k, doc_type, config)
    else:
        result = adapter.query(question, k=k, doc_type=doc_type)
        documents = result["documents"][0]
        metadatas = result["metadatas"][0]

    prompt = build_grounded_prompt(question, documents, metadatas)
    answer = llm_provider.generate(prompt)
    return {"answer": answer, "sources": [m["source"] for m in metadatas]}
