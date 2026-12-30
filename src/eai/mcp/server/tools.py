"""Tool logic for the MCP server (Story 2.2.3).

Everything here is importable without building the embedder, adapter or LLM, and without
touching Chroma. `run_search` reads `.adapter` and `.config` from the context it is given
(duck typing), so this module does not import context.py.

stdout carries the protocol over stdio, so nothing here may print.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import TypedDict

from mcp.server.mcpserver.exceptions import ToolError

from eai.llm.answer_check import answer_problem
from eai.text import one_line

DOC_TYPES = ("primary", "meta")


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
    if value is not None and value not in DOC_TYPES:
        raise ToolError(f"unknown doc_type {value!r}; use 'primary' or 'meta'")


def none_if_empty(value: str | None) -> str | None:
    """An empty string means the same as an omitted doc_type: the whole corpus.

    Some hosts fill every optional field of a tool form and send "" for "no filter". Only the
    exact empty string is treated this way; any other value goes on to validate_doc_type.
    """
    return None if value == "" else value


@contextlib.contextmanager
def tool_errors() -> Iterator[None]:
    """Make failures readable to the client. The SDK sends only a generic message for an
    unhandled exception, so expected and backend failures are re-raised as ToolError."""
    try:
        yield
    except ToolError:
        raise
    except NotImplementedError as exc:
        raise ToolError("this backend does not support the operation") from exc
    except Exception as exc:
        raise ToolError(f"{type(exc).__name__}: {one_line(exc)}") from exc


def run_search(context, query: str, k: int | None, doc_type: str | None) -> list[Hit]:
    """Nearest chunks for a query, in raw vector-distance order (no reranking).

    k defaults to config.retrieval.top_k. A k outside 1..max_results is rejected by the
    adapter itself, and the message reaches the client through tool_errors().
    """
    if not query or not query.strip():
        raise ToolError("query must not be empty")
    doc_type = none_if_empty(doc_type)
    validate_doc_type(doc_type)
    with tool_errors():
        adapter = context.adapter
        if adapter.count() == 0:
            raise ToolError("the collection is empty")
        limit = context.config.retrieval.top_k if k is None else k
        result = adapter.query(query, k=limit, doc_type=doc_type)
        return flatten_query_result(result)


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
