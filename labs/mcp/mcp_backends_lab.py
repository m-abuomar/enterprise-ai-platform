"""Qdrant and pgvector through the MCP server layer (Story 2.4.2 lab, throwaway).

Run from the project folder, inside the app container (the script is read from stdin):
    docker compose exec -T app python - [--ask] < labs/mcp/mcp_backends_lab.py

Goal: record what the `search` and `ask` tools and the eight resources do when the server's
adapter is Qdrant or pgvector instead of Chroma. Nothing here touches Chroma or the default
`capstone_docs` collection or table: each backend gets a lab-only name, created at the start
and dropped at the end. The server layer is used in process through the SDK client, as the
tests do. The adapter methods are also called directly, to show which of them exist.
"""

import argparse
import asyncio
import time

from mcp import Client, MCPError

import eai.registrations  # noqa: F401 - registers loaders, embedders, adapters, providers
from eai.chunking.base import Chunk, make_chunk_id
from eai.embeddings.base import get_embedding_provider_from_config
from eai.mcp.server import app as app_module
from eai.mcp.server.context import ServerContext
from eai.settings import AppConfig
from eai.vector_db.adapters.pgvector import PgvectorAdapter
from eai.vector_db.adapters.qdrant import QdrantAdapter

LAB_NAME = "lab_2_4_2_mcp"  # never the default capstone_docs
QUERY = "virtual environment"
SOURCES = {
    "lab-primary-note.md": (
        "primary",
        ["A virtual environment keeps project packages apart.", "Create one with python -m venv."],
    ),
    "lab-notes-overview.md": ("meta", ["This note describes how the lab notes are organised."]),
}


def build_chunks() -> list[Chunk]:
    chunks = []
    for source, (doc_type, texts) in SOURCES.items():
        for index, text in enumerate(texts):
            chunks.append(
                Chunk(
                    id=make_chunk_id(source, text),
                    text=text,
                    source_id=source,
                    chunk_index=index,
                    metadata={"doc_type": doc_type, "source": source},
                )
            )
    return chunks


def summarise(result) -> str:
    if getattr(result, "is_error", False):
        texts = [getattr(block, "text", "") for block in result.content]
        return ("ERROR (tool): " + " ".join(texts))[:200]
    contents = getattr(result, "contents", None)
    if contents is not None:
        first = contents[0]
        mime = getattr(first, "mime_type", None) or getattr(first, "mimeType", None)
        chars = len(getattr(first, "text", "") or "")
        return f"OK resource: {len(contents)} item(s), mime {mime}, {chars} chars"
    return f"OK tool: {len(result.content)} content block(s)"


async def attempt(label, call) -> None:
    started = time.perf_counter()
    try:
        outcome = summarise(await call())
    except MCPError as exc:
        outcome = f"ERROR (MCPError {getattr(exc, 'code', None)}): {exc}"[:200]
    except Exception as exc:  # the lab records every failure, it does not stop on one
        outcome = f"ERROR ({type(exc).__name__}): {exc}"[:200]
    print(f"  {label:<44} {time.perf_counter() - started:5.1f}s  {outcome}")


def direct_calls(adapter, source: str, chunk_id: str) -> None:
    print("  adapter methods called directly:")
    calls = [
        ("count()", lambda: adapter.count()),
        ("query(k=2)", lambda: adapter.query(QUERY, k=2)),
        ("query(k=2, doc_type='primary')", lambda: adapter.query(QUERY, k=2, doc_type="primary")),
        ("get_all_chunks()", lambda: adapter.get_all_chunks()),
        ("get_all_sources_info()", lambda: adapter.get_all_sources_info()),
        ("get_source_info(source)", lambda: adapter.get_source_info(source)),
        ("get_chunks_for_source(source)", lambda: adapter.get_chunks_for_source(source)),
        ("get_chunk(id)", lambda: adapter.get_chunk(chunk_id)),
    ]
    for label, call in calls:
        try:
            outcome = f"OK ({type(call()).__name__})"
        except NotImplementedError as exc:
            outcome = f"NotImplementedError: {exc}"[:200]
        except Exception as exc:
            outcome = f"ERROR ({type(exc).__name__}): {exc}"[:200]
        print(f"    {label:<40} {outcome}")


async def exercise(name, adapter, config, llm, pipeline, chunks) -> None:
    print(f"=== {name} (lab name {LAB_NAME})")
    adapter.connect()
    adapter.reset()  # the lab-only collection or table, never the default one
    print(f"  upserted {adapter.upsert(chunks)} chunk(s)")
    source, chunk = "lab-primary-note.md", chunks[0]
    direct_calls(adapter, source, chunk.id)
    context = ServerContext(config=config, adapter=adapter, llm=llm, pipeline=pipeline)
    server = app_module.create_server(context)
    print("  through the MCP server layer (in-process SDK client):")
    async with Client(server) as client:
        calls = [
            ("tool search (query only)", lambda: client.call_tool("search", {"query": QUERY})),
            ("tool search (k=2)", lambda: client.call_tool("search", {"query": QUERY, "k": 2})),
            (
                "tool search (doc_type=primary)",
                lambda: client.call_tool("search", {"query": QUERY, "doc_type": "primary"}),
            ),
            ("resource eai://sources", lambda: client.read_resource("eai://sources")),
            (
                "resource eai://sources/type/primary",
                lambda: client.read_resource("eai://sources/type/primary"),
            ),
            (
                "resource eai://sources/source/<source>",
                lambda: client.read_resource(f"eai://sources/source/{source}"),
            ),
            ("resource eai://chunks", lambda: client.read_resource("eai://chunks")),
            (
                "resource eai://chunks/type/primary",
                lambda: client.read_resource("eai://chunks/type/primary"),
            ),
            (
                "resource eai://chunks/source/<source>",
                lambda: client.read_resource(f"eai://chunks/source/{source}"),
            ),
            (
                "resource eai://chunks/source/<source>/0",
                lambda: client.read_resource(f"eai://chunks/source/{source}/0"),
            ),
            (
                "resource eai://chunks/chunk/<id>",
                lambda: client.read_resource(f"eai://chunks/chunk/{chunk.id}"),
            ),
        ]
        if pipeline is not None:
            calls.append(
                (
                    "tool ask (question only)",
                    lambda: client.call_tool(
                        "ask", {"question": "How do I create a virtual environment?"}
                    ),
                )
            )
        for label, call in calls:
            await attempt(label, call)


def cleanup(name, adapter) -> None:
    try:
        if name == "qdrant":
            adapter.client.delete_collection(LAB_NAME)
            still_there = adapter.client.collection_exists(LAB_NAME)
            print(f"  cleanup: collection {LAB_NAME} exists after: {still_there}")
        else:
            with adapter.conn.cursor() as cur:
                cur.execute(f"DROP TABLE IF EXISTS {LAB_NAME};")
                cur.execute("SELECT to_regclass(%s);", (LAB_NAME,))
                exists = cur.fetchone()[0] is not None
            adapter.conn.commit()
            adapter.conn.close()
            print(f"  cleanup: table {LAB_NAME} exists after: {exists}")
    except Exception as exc:
        print(f"  cleanup FAILED: {type(exc).__name__}: {exc} ({LAB_NAME} may remain)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Qdrant and pgvector through the MCP server layer")
    parser.add_argument(
        "--ask",
        action="store_true",
        help="also call ask (needs Ollama, about a minute per backend)",
    )
    args = parser.parse_args()
    assert LAB_NAME != "capstone_docs"
    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    llm = pipeline = None
    if args.ask:
        import eai.rag_pipeline as rag_pipeline
        from eai.llm.base import get_llm_provider_from_config

        llm = get_llm_provider_from_config(config)
        pipeline = rag_pipeline
    chunks = build_chunks()
    limit = config.retrieval.max_results
    backends = (
        ("qdrant", QdrantAdapter(embedder, collection_name=LAB_NAME, max_results=limit)),
        ("pgvector", PgvectorAdapter(embedder, table_name=LAB_NAME, max_results=limit)),
    )
    for name, adapter in backends:
        try:
            asyncio.run(exercise(name, adapter, config, llm, pipeline, chunks))
        except Exception as exc:
            print(f"  {name} stopped: {type(exc).__name__}: {exc}")
        finally:
            cleanup(name, adapter)


if __name__ == "__main__":
    main()
