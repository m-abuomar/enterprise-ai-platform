"""Throwaway lab client for Story 2.3.2: reach the MCP server over streamable HTTP from the
host (127.0.0.1:3002, the published port) with the SDK client, list the tools and call search.

Runs in the host venv, not in the container. The first argument, if given, pins the SDK
client's mode (for example 2026-07-28); without it the default mode is used.
Prints lines that start with "LAB ". Single use; nothing here is merged.
"""

import asyncio
import sys
import time

from mcp import Client

URL = "http://127.0.0.1:3002/mcp"
MODE = sys.argv[1] if len(sys.argv) > 1 else None
OVERALL_TIMEOUT = 120  # a guess, only so a hang ends
ARGS = {
    "query": "Should I create a venv inside the Dev Container?",
    "k": 2,
    "doc_type": "primary",
}


def say(text):
    print(f"LAB {text}", flush=True)


def leaves(exc):
    if hasattr(exc, "exceptions"):
        for sub in exc.exceptions:
            yield from leaves(sub)
    else:
        yield exc


async def go():
    start = time.perf_counter()
    kwargs = {} if MODE is None else {"mode": MODE}
    async with Client(URL, **kwargs) as client:
        say(f"entered after {time.perf_counter() - start:.2f} s (mode={MODE!r})")
        listed = await client.list_tools()
        say(f"tools: {[t.name for t in listed.tools]}")
        t = time.perf_counter()
        result = await client.call_tool("search", ARGS)
        hits = (result.structured_content or {}).get("result", [])
        say(f"search: {time.perf_counter() - t:.2f} s is_error={result.is_error} hits={len(hits)}")
        say(f"search sources: {[h.get('source') for h in hits]}")


def main():
    try:
        asyncio.run(asyncio.wait_for(go(), OVERALL_TIMEOUT))
    except TimeoutError:
        say(f"timed out after {OVERALL_TIMEOUT} s")
        return 1
    except Exception as exc:
        for leaf in leaves(exc):
            say(f"failed: {type(leaf).__name__}: {str(leaf)[:300]}")
        return 1
    say("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
