"""The query side of the RAG pipeline: retrieve -> (rerank) -> generate.

answer_question() supports four retrieval modes (vector | keyword | hybrid | all) from
config.retrieval.mode, plus optional cross-encoder reranking from config.reranker.enabled.
Either can be overridden per call. mode="all" skips vector/BM25 scoring and requires
reranking. Modes other than vector are Chroma-only (see VectorDBAdapter.get_all_chunks()).

Passing k, doc_type and mode all explicitly skips AppConfig.load(); use_reranker then
defaults to False. See notes/advanced-chunking-hybrid-search-overview.md.
"""

from eai.chunking.chunk import Chunk
from eai.llm.base import LLMProvider
from eai.retrieval.hybrid import reciprocal_rank_fusion
from eai.retrieval.keyword import KeywordSearchIndex
from eai.retrieval.reranking import rerank
from eai.settings import AppConfig, RerankerConfig, RetrievalMode
from eai.vector_db.base import VectorDBAdapter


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


def retrieve_chunks(
    adapter: VectorDBAdapter,
    question: str,
    mode: RetrievalMode,
    doc_type: str | None,
    k: int,
    reranker_model: str | None,
    candidate_depth: int,
    rrf_k: int,
) -> list[Chunk]:
    """Returns the top k chunks, best-first. reranker_model=None skips reranking."""
    use_reranker = reranker_model is not None
    candidates = _resolve_candidates(
        adapter, question, mode, doc_type, k, use_reranker, candidate_depth, rrf_k
    )
    if use_reranker:
        return rerank(question, candidates, reranker_model, top_n=k)
    return candidates[:k]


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

    reranker_model = None
    if use_reranker:
        reranker_cfg = config.reranker if config is not None else RerankerConfig()
        reranker_model = reranker_cfg.model_name

    candidates = retrieve_chunks(
        adapter, question, mode, doc_type, k, reranker_model, candidate_depth, rrf_k
    )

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
