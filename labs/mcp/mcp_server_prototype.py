"""Throwaway MCP server prototype (Story 2.2.2 Lab). Not part of src/.

Serves `search`, `ask` and the eight resources of the 2.2.2 design table on the
real index. The lookups the design wants on the adapter live in ChromaLookups below,
with the signatures the adapter methods would have; in 2.2.4 the class body moves into
ChromaAdapter (with a NotImplementedError default on the base class). Nothing else in
the server touches the Chroma collection directly.

Setup is built once in create_server() and timed piece by piece (stderr + TIMINGS).
stdio carries the protocol on stdout, so nothing here may print to stdout.
"""

import argparse
import contextlib
import json
import logging
import sys
import time
from typing import TypedDict

from mcp import MCPError
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
log = logging.getLogger("mcp_server_prototype")

DOC_TYPES = ("primary", "meta")
INVALID_PARAMS = -32602
TIMINGS: dict[str, float] = {}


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


def _timed(name, fn):
    start = time.perf_counter()
    value = fn()
    TIMINGS[name] = time.perf_counter() - start
    log.info("setup %s: %.2f s", name, TIMINGS[name])
    return value


def _to_chunks(result):
    """Rebuild Chunk objects from a Chroma get() result, as get_all_chunks does."""
    from eai.chunking.base import Chunk

    chunks = []
    for cid, text, meta in zip(result["ids"], result["documents"], result["metadatas"]):
        meta = dict(meta or {})
        source_id = meta.pop("source", "")
        chunk_index = meta.pop("chunk_index", 0)
        chunks.append(
            Chunk(id=cid, text=text, source_id=source_id, chunk_index=chunk_index, metadata=meta)
        )
    return chunks


class ChromaLookups:
    """Lab stand-in for the adapter methods 2.2.4 will add (Chroma only)."""

    def __init__(self, adapter):
        self._collection = adapter.collection

    def count(self) -> int:
        return self._collection.count()

    def get_chunks_for_source(self, source_id, chunk_index=None):
        """Chunks of one source sorted by chunk_index; with chunk_index, only that one."""
        if chunk_index is None:
            where = {"source": source_id}
        else:
            where = {"$and": [{"source": source_id}, {"chunk_index": chunk_index}]}
        result = self._collection.get(include=["documents", "metadatas"], where=where)
        return sorted(_to_chunks(result), key=lambda c: c.chunk_index)

    def get_chunk(self, chunk_id):
        """One chunk by id, or None when the id is unknown."""
        result = self._collection.get(ids=[chunk_id], include=["documents", "metadatas"])
        chunks = _to_chunks(result)
        return chunks[0] if chunks else None

    def get_source_info(self, source_id):
        """doc_type and chunk_count of one source (metadata only), or None if unknown."""
        result = self._collection.get(include=["metadatas"], where={"source": source_id})
        metas = result["metadatas"]
        if not metas:
            return None
        doc_type = (metas[0] or {}).get("doc_type")
        return {"source": source_id, "doc_type": doc_type, "chunk_count": len(metas)}


def _imports():
    import eai.registrations  # noqa: F401 - registers plugins
    from eai.embeddings.base import get_embedding_provider_from_config
    from eai.llm.base import get_llm_provider_from_config
    from eai.rag.pipeline import answer_question
    from eai.settings import AppConfig, DeploymentSettings
    from eai.settings.overrides import apply_config_overrides
    from eai.vector_db.base import get_adapter

    return {
        "get_embedding_provider_from_config": get_embedding_provider_from_config,
        "apply_config_overrides": apply_config_overrides,
        "get_llm_provider_from_config": get_llm_provider_from_config,
        "answer_question": answer_question,
        "AppConfig": AppConfig,
        "DeploymentSettings": DeploymentSettings,
        "get_adapter": get_adapter,
    }


def create_server(collection_name=None, mode=None, reranker=None):
    """Build the server. collection_name None = the production collection (read-only
    use: it must already exist, otherwise this raises and creates nothing)."""
    m = _timed("imports", _imports)
    config = _timed(
        "config",
        lambda: m["apply_config_overrides"](m["AppConfig"].load(), mode=mode, reranker=reranker),
    )

    if collection_name is None:

        def _check_production():
            import chromadb

            from eai.vector_db.adapters.chroma import DEFAULT_COLLECTION

            dep = m["DeploymentSettings"]()
            client = chromadb.HttpClient(host=dep.chroma_host, port=dep.chroma_port)
            client.get_collection(DEFAULT_COLLECTION)  # raises if missing, creates nothing

        _timed("production_collection_check", _check_production)

    embedder = _timed("embedder", lambda: m["get_embedding_provider_from_config"](config))

    def _adapter():
        a = m["get_adapter"](config.vector_db, embedder)
        if collection_name:
            a.collection_name = collection_name  # read by connect()
        a.connect()
        return a

    adapter = _timed("adapter_connect", _adapter)
    lookups = ChromaLookups(adapter)
    llm = _timed("llm_provider", lambda: m["get_llm_provider_from_config"](config))
    answer_question = m["answer_question"]

    server = MCPServer("eai-prototype", version="0.0.0-lab")

    # ---- helpers -------------------------------------------------------------------

    def _json(obj):
        return json.dumps(obj, ensure_ascii=False)

    def _chunk_dict(cid, text, meta):
        meta = meta or {}
        return {
            "id": cid,
            "source": meta.get("source", ""),
            "chunk_index": meta.get("chunk_index", 0),
            "doc_type": meta.get("doc_type"),
            "text": text,
        }

    def _from_chunk(c):
        return {
            "id": c.id,
            "source": c.source_id,
            "chunk_index": c.chunk_index,
            "doc_type": c.metadata.get("doc_type"),
            "text": c.text,
        }

    def _sorted(rows):
        return sorted(rows, key=lambda r: (r["source"], r["chunk_index"]))

    def _sources(rows):
        seen = {}
        for r in rows:
            entry = seen.setdefault(
                r["source"], {"source": r["source"], "doc_type": r["doc_type"], "chunk_count": 0}
            )
            entry["chunk_count"] += 1
        return [seen[s] for s in sorted(seen)]

    def _check_doc_type_tool(value):
        if value is not None and value not in DOC_TYPES:
            raise ToolError(f"unknown doc_type {value!r}; use 'primary' or 'meta'")

    def _check_doc_type_resource(value):
        if value not in DOC_TYPES:
            raise MCPError(
                code=INVALID_PARAMS,
                message=f"unknown doc_type {value!r}; use 'primary' or 'meta'",
            )

    @contextlib.contextmanager
    def _tool_errors():
        try:
            yield
        except ToolError:
            raise
        except NotImplementedError as exc:
            raise ToolError("this backend does not support the operation") from exc
        except Exception as exc:
            raise ToolError(f"{type(exc).__name__}: {exc}") from exc

    @contextlib.contextmanager
    def _resource_errors():
        try:
            yield
        except (MCPError, ResourceError):
            raise
        except NotImplementedError as exc:
            raise ResourceError("this backend does not support the operation") from exc
        except Exception as exc:
            raise ResourceError(f"{type(exc).__name__}: {exc}") from exc

    # ---- tools ---------------------------------------------------------------------

    @server.tool()
    def search(query: str, k: int | None = None, doc_type: str | None = None) -> list[Hit]:
        """Nearest chunks for a query, in raw vector-distance order.

        No reranking and no generation; `ask` reranks (when enabled in config), so its
        sources can differ.
        """
        _check_doc_type_tool(doc_type)
        if k is not None and k < 1:
            raise ToolError("k must be at least 1")
        with _tool_errors():
            if lookups.count() == 0:
                raise ToolError("the collection is empty")
            result = adapter.query(
                query, k=config.retrieval.top_k if k is None else k, doc_type=doc_type
            )
            hits = []
            for cid, text, md, dist in zip(
                result["ids"][0],
                result["documents"][0],
                result["metadatas"][0],
                result["distances"][0],
            ):
                hits.append({**_chunk_dict(cid, text, md), "distance": dist})
            return hits

    @server.tool()
    def ask(question: str, k: int | None = None, doc_type: str | None = None) -> AskResult:
        """Answer a question through the RAG pipeline (retrieval, rerank, generation).

        Sources follow the reranked order and are not deduplicated.
        """
        _check_doc_type_tool(doc_type)
        with _tool_errors():
            if lookups.count() == 0:
                raise ToolError("the collection is empty")
            result = answer_question(adapter, llm, question, k=k, doc_type=doc_type, config=config)
            return {key: result[key] for key in ("answer", "sources", "contexts")}

    # ---- resources -----------------------------------------------------------------

    @server.resource("eai://sources", mime_type="application/json")
    def sources_all() -> str:
        """All sources, each with its doc_type and chunk_count."""
        with _resource_errors():
            return _json(_sources([_from_chunk(c) for c in adapter.get_all_chunks()]))

    @server.resource("eai://sources/type/{doc_type}", mime_type="application/json")
    def sources_by_type(doc_type: str) -> str:
        """Sources under one doc_type (primary or meta), with chunk_count."""
        _check_doc_type_resource(doc_type)
        with _resource_errors():
            return _json(_sources([_from_chunk(c) for c in adapter.get_all_chunks(doc_type)]))

    @server.resource("eai://sources/source/{source}", mime_type="application/json")
    def source_info(source: str) -> str:
        """One source: doc_type and chunk_count."""
        with _resource_errors():
            info = lookups.get_source_info(source)
            if info is None:
                raise MCPError(code=INVALID_PARAMS, message=f"unknown source {source!r}")
            return _json(info)

    @server.resource("eai://chunks", mime_type="application/json")
    def chunks_all() -> str:
        """All chunks."""
        with _resource_errors():
            return _json(_sorted([_from_chunk(c) for c in adapter.get_all_chunks()]))

    @server.resource("eai://chunks/type/{doc_type}", mime_type="application/json")
    def chunks_by_type(doc_type: str) -> str:
        """All chunks under one doc_type (primary or meta)."""
        _check_doc_type_resource(doc_type)
        with _resource_errors():
            return _json(_sorted([_from_chunk(c) for c in adapter.get_all_chunks(doc_type)]))

    @server.resource("eai://chunks/source/{source}", mime_type="application/json")
    def chunks_by_source(source: str) -> str:
        """All chunks of one source, in chunk_index order."""
        with _resource_errors():
            rows = [_from_chunk(c) for c in lookups.get_chunks_for_source(source)]
            if not rows:
                raise MCPError(code=INVALID_PARAMS, message=f"unknown source {source!r}")
            return _json(rows)

    @server.resource("eai://chunks/source/{source}/{chunk_index}", mime_type="application/json")
    def chunk_by_index(source: str, chunk_index: str) -> str:
        """One chunk, by source and chunk_index."""
        try:
            wanted = int(chunk_index)
        except ValueError:
            raise MCPError(
                code=INVALID_PARAMS, message=f"chunk_index must be an integer, got {chunk_index!r}"
            ) from None
        with _resource_errors():
            chunks = lookups.get_chunks_for_source(source, wanted)
            if not chunks:
                raise MCPError(
                    code=INVALID_PARAMS, message=f"no chunk {wanted} in source {source!r}"
                )
            return _json(_from_chunk(chunks[0]))

    @server.resource("eai://chunks/chunk/{chunk_id}", mime_type="application/json")
    def chunk_by_id(chunk_id: str) -> str:
        """One chunk, by its id."""
        with _resource_errors():
            chunk = lookups.get_chunk(chunk_id)
            if chunk is None:
                raise MCPError(code=INVALID_PARAMS, message=f"unknown chunk id {chunk_id!r}")
            return _json(_from_chunk(chunk))

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP server prototype (Lab 2.2.2)")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--port", type=int, default=3001)
    parser.add_argument("--collection", default=None, help="throwaway collection name")
    parser.add_argument("--mode", default=None, help="retrieval mode override")
    parser.add_argument("--reranker", choices=["true", "false"], default=None)
    args = parser.parse_args()
    reranker = None if args.reranker is None else args.reranker == "true"
    log.info("starting transport=%s collection=%s", args.transport, args.collection)
    server = create_server(args.collection, mode=args.mode, reranker=reranker)
    try:
        if args.transport == "stdio":
            server.run()
        else:
            server.run(transport="streamable-http", port=args.port)
    except KeyboardInterrupt:
        log.info("stopped by Ctrl+C")


if __name__ == "__main__":
    main()
