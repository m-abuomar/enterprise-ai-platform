"""Throwaway lab for Story 2.3.2: use the real MCP server's tools from an SDK client.

Starts `python -m eai.mcp.server` over stdio on a collection of its own, lists the tools,
calls search twice and once more with other arguments, then calls ask once. Prints timings
and result shapes as lines that start with "LAB ". Single run; nothing here is merged.

The production collection (capstone_docs) is only counted, with get_collection, before and
after. The lab collection is deleted at the end and the list of collections is printed.

Run from the host (see the Jira task for the exact command):
  docker compose exec -T -e PYTHONPATH=/app/src:/app app python labs/mcp/mcp_client_lab.py
"""

import asyncio
import os
import sys
import time
from pathlib import Path

import chromadb
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

import eai.registrations  # noqa: F401 - registers embedders and adapters
from eai.chunking.base import Chunk, make_chunk_id
from eai.embeddings.base import get_embedding_provider_from_config
from eai.mcp.client.consumer import exception_leaves
from eai.settings import AppConfig, DeploymentSettings
from eai.vector_db.adapters.chroma import ChromaAdapter
from tests.mcp.server.mcp_server_fixture import CORPUS, QUESTION
from tests.mcp.server.real_server_helpers import real_server_processes

LAB_COLLECTION = "lab_2_3_2_client"
PRODUCTION = "capstone_docs"
SRC = Path(__file__).resolve().parents[2] / "src"
OVERALL_TIMEOUT = 900  # a guess, only so a hang ends; not a measurement


def say(text):
    print(f"LAB {text}", flush=True)


def chroma_client():
    deployment = DeploymentSettings()
    return chromadb.HttpClient(host=deployment.chroma_host, port=deployment.chroma_port)


def collection_names(client):
    return sorted(c.name if hasattr(c, "name") else str(c) for c in client.list_collections())


def production_counts(client):
    collection = client.get_collection(PRODUCTION)
    primary = len(collection.get(where={"doc_type": "primary"}, include=[])["ids"])
    return collection.count(), primary


def build_lab_collection():
    adapter = ChromaAdapter(
        get_embedding_provider_from_config(AppConfig.load()), collection_name=LAB_COLLECTION
    )
    adapter.connect()
    chunks = [
        Chunk(
            id=make_chunk_id(source, text),
            text=text,
            source_id=source,
            chunk_index=0,
            metadata={"doc_type": doc_type},
        )
        for source, doc_type, text in CORPUS
    ]
    adapter.upsert(chunks)
    say(f"lab collection {LAB_COLLECTION}: {adapter.count()} chunks")


def describe(label, seconds, result):
    blocks = result.content
    types = sorted({getattr(b, "type", type(b).__name__) for b in blocks})
    structured = result.structured_content
    say(
        f"{label}: {seconds:.2f} s is_error={result.is_error} blocks={len(blocks)} "
        f"block_types={types} structured={type(structured).__name__}"
    )
    if isinstance(structured, dict):
        say(f"{label}: structured keys={sorted(structured)}")
        if "result" in structured:
            hits = structured["result"]
            say(f"{label}: hits={len(hits)} sources={[h.get('source') for h in hits]}")
            say(f"{label}: distances={[round(h.get('distance', -1), 4) for h in hits]}")
        if "answer" in structured:
            say(
                f"{label}: answer_chars={len(structured['answer'])} "
                f"sources={structured.get('sources')} "
                f"contexts={len(structured.get('contexts', []))}"
            )
            say(f"{label}: answer starts: {structured['answer'][:200]!r}")
    first = getattr(blocks[0], "text", "") if blocks else ""
    say(f"{label}: first block ({len(first)} chars): {first[:160]!r}")


async def timed(label, awaitable):
    start = time.perf_counter()
    result = await awaitable
    describe(label, time.perf_counter() - start, result)
    return result


async def run_client():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp.server"],
        env={**os.environ, "PYTHONPATH": str(SRC), "EAI_MCP_COLLECTION": LAB_COLLECTION},
    )
    start = time.perf_counter()
    async with Client(stdio_client(params)) as client:
        say(f"client entered after {time.perf_counter() - start:.2f} s")

        t = time.perf_counter()
        listed = await client.list_tools()
        say(f"list_tools: {time.perf_counter() - t:.2f} s")
        for tool in listed.tools:
            schema = tool.input_schema if isinstance(tool.input_schema, dict) else {}
            say(f"tool {tool.name}: arguments={sorted(schema.get('properties', {}))}")

        args = {"query": QUESTION, "k": 2, "doc_type": "primary"}
        await timed("search 1 (first)", client.call_tool("search", args))
        await timed("search 2 (same args)", client.call_tool("search", args))
        other = {"query": "How big is Jupiter?", "k": 3}
        await timed("search 3 (other args, no doc_type)", client.call_tool("search", other))

        ask_args = {"question": QUESTION, "k": 2, "doc_type": "primary"}
        await timed("ask", client.call_tool("ask", ask_args))
        say(f"total in client block: {time.perf_counter() - start:.2f} s")


def main():
    client = chroma_client()
    names = collection_names(client)
    if LAB_COLLECTION in names:
        say(f"{LAB_COLLECTION} already exists; refusing to run (not created by this script)")
        return 2
    before = production_counts(client)
    say(f"production before: total={before[0]} primary={before[1]}")
    procs_before = real_server_processes()
    status = 0
    try:
        build_lab_collection()
        asyncio.run(asyncio.wait_for(run_client(), OVERALL_TIMEOUT))
    except TimeoutError:
        say(f"timed out after {OVERALL_TIMEOUT} s (overall guard, not an SDK limit)")
        status = 1
    except Exception as exc:
        for leaf in exception_leaves(exc):
            say(f"failed: {type(leaf).__name__}: {leaf}")
        status = 1
    finally:
        try:
            client.delete_collection(LAB_COLLECTION)
        except Exception as exc:
            say(f"could not delete {LAB_COLLECTION}: {type(exc).__name__}: {exc}")
        say(f"collections after: {collection_names(client)}")
        after = production_counts(client)
        say(f"production after: total={after[0]} primary={after[1]} same={before == after}")
        say(f"leftover server processes: {real_server_processes() != procs_before}")
    say("DONE" if status == 0 else f"ENDED with status {status}")
    return status


if __name__ == "__main__":
    sys.exit(main())
