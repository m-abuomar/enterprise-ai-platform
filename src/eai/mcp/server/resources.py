"""Resource logic for the MCP server (Story 2.2.4).

Plain functions over a context (duck typed: only `.adapter` is read), so this module can be
tested without the SDK, Chroma or a model, and importing it loads nothing heavy. app.py
registers these as the eight eai:// resources.

Errors: an unknown source, chunk id or doc_type and a bad chunk_index are the caller's mistake,
so they raise MCPError with code -32602. A failing backend raises ResourceError (the client
sees -32603 with a readable message).

stdout carries the protocol over stdio, so nothing here may print.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator

from mcp import MCPError
from mcp.server.mcpserver.exceptions import ResourceError

from eai.mcp.server.tools import DOC_TYPES
from eai.text import one_line

INVALID_PARAMS = -32602
MIME_TYPE = "application/json"


def to_json(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def chunk_to_dict(chunk) -> dict:
    return {
        "id": chunk.id,
        "source": chunk.source_id,
        "chunk_index": chunk.chunk_index,
        "doc_type": chunk.metadata.get("doc_type"),
        "text": chunk.text,
    }


def sorted_chunk_dicts(chunks) -> list[dict]:
    """Chunks as dicts, ordered by source and then chunk_index."""
    rows = [chunk_to_dict(chunk) for chunk in chunks]
    return sorted(rows, key=lambda row: (row["source"], row["chunk_index"]))


def validate_doc_type(value: str) -> None:
    if value not in DOC_TYPES:
        raise MCPError(
            code=INVALID_PARAMS, message=f"unknown doc_type {value!r}; use 'primary' or 'meta'"
        )


def parse_chunk_index(value: str) -> int:
    """The URI carries the index as text. Only plain digits are accepted."""
    if not (value.isascii() and value.isdigit()):
        raise MCPError(
            code=INVALID_PARAMS,
            message=f"chunk_index must be a non-negative integer, got {value!r}",
        )
    return int(value)


@contextlib.contextmanager
def resource_errors() -> Iterator[None]:
    """Make backend failures readable to the client. MCPError and ResourceError pass through."""
    try:
        yield
    except (MCPError, ResourceError):
        raise
    except NotImplementedError as exc:
        raise ResourceError("this backend does not support the operation") from exc
    except Exception as exc:
        raise ResourceError(f"{type(exc).__name__}: {one_line(exc)}") from exc


def list_sources(context, doc_type: str | None = None) -> str:
    """All sources, or the sources under one doc_type, with chunk_count."""
    if doc_type is not None:
        validate_doc_type(doc_type)
    with resource_errors():
        return to_json(context.adapter.get_all_sources_info(doc_type))


def get_source_info(context, source: str) -> str:
    """One source: doc_type and chunk_count (same name as the adapter lookup it wraps)."""
    with resource_errors():
        info = context.adapter.get_source_info(source)
        if info is None:
            raise MCPError(code=INVALID_PARAMS, message=f"unknown source {source!r}")
        return to_json(info)


def list_chunks(context, doc_type: str | None = None) -> str:
    """All chunks, or the chunks under one doc_type."""
    if doc_type is not None:
        validate_doc_type(doc_type)
    with resource_errors():
        return to_json(sorted_chunk_dicts(context.adapter.get_all_chunks(doc_type)))


def get_source_chunks(context, source: str) -> str:
    """All chunks of one source, in chunk_index order."""
    with resource_errors():
        chunks = context.adapter.get_chunks_for_source(source)
        if not chunks:
            raise MCPError(code=INVALID_PARAMS, message=f"unknown source {source!r}")
        return to_json([chunk_to_dict(chunk) for chunk in chunks])


def get_chunk_at(context, source: str, chunk_index: str) -> str:
    """One chunk, by source and chunk_index (the index arrives as text)."""
    wanted = parse_chunk_index(chunk_index)
    with resource_errors():
        chunks = context.adapter.get_chunks_for_source(source, wanted)
        if not chunks:
            raise MCPError(code=INVALID_PARAMS, message=f"no chunk {wanted} in source {source!r}")
        return to_json(chunk_to_dict(chunks[0]))


def get_chunk_by_id(context, chunk_id: str) -> str:
    """One chunk, by its id."""
    with resource_errors():
        chunk = context.adapter.get_chunk(chunk_id)
        if chunk is None:
            raise MCPError(code=INVALID_PARAMS, message=f"unknown chunk id {chunk_id!r}")
        return to_json(chunk_to_dict(chunk))
