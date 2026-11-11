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

DOC_TYPES = ("primary", "meta")


class Hit(TypedDict):
    id: str
    source: str
    chunk_index: int
    doc_type: str | None
    text: str
    distance: float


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
        raise ToolError(f"{type(exc).__name__}: {exc}") from exc


def run_search(context, query: str, k: int | None, doc_type: str | None) -> list[Hit]:
    """Nearest chunks for a query, in raw vector-distance order (no reranking).

    k defaults to config.retrieval.top_k. A k outside 1..max_results is rejected by the
    adapter itself, and the message reaches the client through tool_errors().
    """
    if not query or not query.strip():
        raise ToolError("query must not be empty")
    validate_doc_type(doc_type)
    with tool_errors():
        adapter = context.adapter
        if adapter.count() == 0:
            raise ToolError("the collection is empty")
        limit = context.config.retrieval.top_k if k is None else k
        result = adapter.query(query, k=limit, doc_type=doc_type)
        return flatten_query_result(result)
