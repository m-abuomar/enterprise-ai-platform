"""Tool logic for the MCP server (Story 2.2.3).

Everything here is importable without building the embedder, adapter or LLM, and without
touching Chroma. `run_search` reads `.adapter` and `.config` from the context it is given
(duck typing), so this module does not import context.py.

stdout carries the protocol over stdio, so nothing here may print.
"""

from __future__ import annotations

import contextlib
from typing import TypedDict

from mcp.server.mcpserver.exceptions import ToolError

from eai.chunking.chunk import Chunk
from eai.llm.answer_check import answer_problem
from eai.loaders.doc_type import doc_type_problem
from eai.mcp.server.failures import readable_errors


class Hit(TypedDict):
    id: str
    source: str
    chunk_index: int
    doc_type: str | None
    text: str
    distance: float


class AskResult(TypedDict):
    answer: str
    sources: list[str]
    contexts: list[str]


def flatten_query_result(result: dict) -> list[Hit]:
    """Turn Chroma's nested query result (one inner list per query text) into one entry
    per chunk, keeping the order. Only the first query text is read."""
    ids = result["ids"][0]
    documents = result["documents"][0]
    metadatas = result["metadatas"][0]
    distances = result["distances"][0]
    if not len(ids) == len(documents) == len(metadatas) == len(distances):
        raise ValueError("query result lists have different lengths")

    hits: list[Hit] = []
    for chunk_id, text, meta, distance in zip(ids, documents, metadatas, distances):
        meta = meta or {}
        hits.append(
            {
                "id": chunk_id,
                "source": meta.get("source", ""),
                "chunk_index": meta.get("chunk_index", 0),
                "doc_type": meta.get("doc_type"),
                "text": text,
                "distance": distance,
            }
        )
    return hits


def validate_doc_type(value: str | None) -> None:
    """None (whole corpus), 'primary' or 'meta'; anything else is a ToolError."""
    if value is not None and (problem := doc_type_problem(value)):
        raise ToolError(problem)


def none_if_empty(value: str | None) -> str | None:
    """An empty string means the same as an omitted doc_type: the whole corpus.

    Some hosts fill every optional field of a tool form and send "" for "no filter". Only the
    exact empty string is treated this way; any other value goes on to validate_doc_type.
    """
    return None if value == "" else value


def tool_errors() -> contextlib.AbstractContextManager[None]:
    """Expected and backend failures are re-raised as ToolError."""
    return readable_errors(ToolError)


def _rerank_hits(context, query: str, hits: list[Hit], top_n: int) -> list[Hit]:
    """The top_n hits in the order the configured cross-encoder gives them."""
    if not hits:
        return []
    chunks = [
        Chunk.from_stored(
            hit["id"],
            hit["text"],
            {key: hit[key] for key in ("source", "chunk_index", "doc_type")},
        )
        for hit in hits
    ]
    hit_of = {id(chunk): hit for chunk, hit in zip(chunks, hits, strict=True)}
    model = context.config.reranker.model_name
    ranked = context.pipeline.rerank(query, chunks, model, top_n=top_n)
    return [hit_of[id(chunk)] for chunk in ranked]


def run_search(
    context, query: str, k: int | None, doc_type: str | None, rerank: bool | None = None
) -> list[Hit]:
    """Nearest chunks for a query; rerank None means the configured reranker.enabled.

    k defaults to config.retrieval.top_k. A k outside 1..max_results is rejected by the
    adapter itself, and the message reaches the client through tool_errors(). Without
    reranking the order is the raw vector distance. With it, hybrid_search.candidate_depth
    chunks are fetched and the best k of them returned in the reranker's order, as the direct
    retrieval does in vector mode.
    """
    if not query or not query.strip():
        raise ToolError("query must not be empty")
    doc_type = none_if_empty(doc_type)
    validate_doc_type(doc_type)
    with tool_errors():
        adapter = context.adapter
        if adapter.count() == 0:
            raise ToolError("the collection is empty")
        config = context.config
        top_k = config.retrieval.top_k if k is None else k
        if not (config.reranker.enabled if rerank is None else rerank):
            return flatten_query_result(adapter.query(query, k=top_k, doc_type=doc_type))
        # A k the adapter would reject is passed on, so the error is the same without reranking.
        depth = max(config.hybrid_search.candidate_depth, top_k) if top_k >= 1 else top_k
        result = adapter.query(query, k=depth, doc_type=doc_type)
        return _rerank_hits(context, query, flatten_query_result(result), top_k)


def run_ask(context, question: str, k: int | None, doc_type: str | None) -> AskResult:
    """Answer a question through the RAG pipeline (retrieval, rerank when enabled, generation).

    Unlike search, the sources follow the pipeline's own order (reranked when the reranker is
    enabled in config) and are not deduplicated. doc_type None means the whole corpus, as in
    search, so it is passed on as an empty string: the pipeline would otherwise replace None
    with the configured retrieval.doc_type. k is checked here, from 1 to retrieval.max_results,
    because the adapter does not see k when the pipeline fetches candidate_depth instead.

    The pipeline is read from the context (context.pipeline.answer_question), so tests can
    hand in a fake and this module imports nothing heavy.
    """
    if not question or not question.strip():
        raise ToolError("question must not be empty")
    doc_type = none_if_empty(doc_type)
    validate_doc_type(doc_type)
    with tool_errors():
        config = context.config
        limit = config.retrieval.max_results
        if k is not None and not 1 <= k <= limit:
            raise ToolError(f"k must be between 1 and {limit}, got {k}")
        adapter = context.adapter
        if adapter.count() == 0:
            raise ToolError("the collection is empty")
        result = context.pipeline.answer_question(
            adapter,
            context.llm,
            question,
            k=k,
            doc_type="" if doc_type is None else doc_type,
            config=config,
        )
        if problem := answer_problem(result["answer"]):
            raise ToolError(problem)
        return {
            "answer": result["answer"],
            "sources": list(result["sources"]),
            "contexts": list(result["contexts"]),
        }
