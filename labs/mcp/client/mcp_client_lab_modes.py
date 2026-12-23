"""Throwaway lab for Story 2.3.2, part 2: connect modes and a short client timeout.

Two runs, each with its own server start over stdio, on the lab collection:
  A: default mode (the SDK default, "auto"): time to enter, which handshake result the
     session holds, first search.
  B: mode pinned to "2026-07-28": the same, then ask with read_timeout_seconds=5 (which
     exception, how fast), then a search on the same session.
Prints lines that start with "LAB ". Single run; nothing here is merged.

Run from the host:
  docker compose exec -T -e PYTHONPATH=/app/src:/app app \\
      python labs/mcp/client/mcp_client_lab_modes.py
"""

import asyncio
import os
import sys
import time

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from eai.mcp.client.consumer import exception_leaves
from labs.mcp.client.mcp_client_lab import (
    LAB_COLLECTION,
    SRC,
    build_lab_collection,
    chroma_client,
    collection_names,
    production_counts,
    say,
    timed,
)
from tests.mcp.server.mcp_server_fixture import QUESTION
from tests.mcp.server.real_server_helpers import real_server_processes

SEARCH = {"query": QUESTION, "k": 2, "doc_type": "primary"}
ASK = {"question": QUESTION, "k": 2, "doc_type": "primary"}
PINNED = "2026-07-28"
OVERALL_TIMEOUT = 600  # a guess, only so a hang ends


def path_info(label, client):
    session = client.session
    say(
        f"{label}: protocol_version={getattr(session, 'protocol_version', None)} "
        f"discover_result={getattr(session, 'discover_result', None) is not None} "
        f"initialize_result={getattr(session, 'initialize_result', None) is not None}"
    )


async def scenario(label, mode, short_ask):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp.server"],
        env={**os.environ, "PYTHONPATH": str(SRC), "EAI_MCP_COLLECTION": LAB_COLLECTION},
    )
    kwargs = {} if mode is None else {"mode": mode}
    start = time.perf_counter()
    async with Client(stdio_client(params), **kwargs) as client:
        say(f"{label}: entered after {time.perf_counter() - start:.2f} s (mode={mode!r})")
        path_info(label, client)
        await timed(f"{label} search first", client.call_tool("search", SEARCH))
        if short_ask:
            t = time.perf_counter()
            try:
                result = await client.call_tool("ask", ASK, read_timeout_seconds=5)
                elapsed = time.perf_counter() - t
                say(f"{label}: 5 s limit, ask returned after {elapsed:.2f} s")
                say(f"{label}: is_error={result.is_error}")
            except Exception as exc:
                elapsed = time.perf_counter() - t
                for leaf in exception_leaves(exc):
                    say(f"{label}: 5 s limit, ask raised after {elapsed:.2f} s")
                    say(
                        f"{label}: {type(leaf).__name__} code={getattr(leaf, 'code', None)} "
                        f"{str(leaf)[:200]!r}"
                    )
            await timed(f"{label} search after the timeout", client.call_tool("search", SEARCH))
    say(f"{label}: client block took {time.perf_counter() - start:.2f} s")


def run(label, mode, short_ask, procs_before):
    try:
        asyncio.run(asyncio.wait_for(scenario(label, mode, short_ask), OVERALL_TIMEOUT))
    except TimeoutError:
        say(f"{label}: timed out after {OVERALL_TIMEOUT} s (overall guard, not an SDK limit)")
        return 1
    except Exception as exc:
        for leaf in exception_leaves(exc):
            say(f"{label}: failed: {type(leaf).__name__}: {leaf}")
        return 1
    finally:
        time.sleep(5)
        say(f"{label}: leftover server processes: {real_server_processes() != procs_before}")
    return 0


def main():
    client = chroma_client()
    if LAB_COLLECTION in collection_names(client):
        say(f"{LAB_COLLECTION} already exists; refusing to run (not created by this script)")
        return 2
    before = production_counts(client)
    say(f"production before: total={before[0]} primary={before[1]}")
    procs_before = real_server_processes()
    status = 0
    try:
        build_lab_collection()
        status |= run("A default", None, False, procs_before)
        status |= run("B pinned", PINNED, True, procs_before)
    finally:
        try:
            client.delete_collection(LAB_COLLECTION)
        except Exception as exc:
            say(f"could not delete {LAB_COLLECTION}: {type(exc).__name__}: {exc}")
        say(f"collections after: {collection_names(client)}")
        after = production_counts(client)
        say(f"production after: total={after[0]} primary={after[1]} same={before == after}")
    say("DONE" if status == 0 else f"ENDED with status {status}")
    return status


if __name__ == "__main__":
    sys.exit(main())
