"""Run the consumer against the real MCP server over stdio (Story 2.3.3).

The server is started as a child process with this process's environment, so
EAI_MCP_COLLECTION, OLLAMA_HOST, the Chroma address and PYTHONPATH reach it as they are.
The SDK reports a server that dies as only `Connection closed`, so the child's stderr is
captured in a temporary file (stdio_client's errlog) and its last lines are added to the error.

The start limit covers only the connect (the server needed 24 to 38 s in the 2.3.2 lab); once
the session is up it is switched off and each call has its own read timeout. An exception
that leaves `async with Client(...)` arrives wrapped in exception groups, so the leaves are
flattened before they are mapped.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile

from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from eai.mcp_client.consumer import (
    DEFAULT_ASK_TIMEOUT,
    DEFAULT_SEARCH_TIMEOUT,
    ConsumerError,
    ConsumerResult,
    ConsumerTimeout,
    ServerStartFailed,
    run_question,
)

CONNECTION_CLOSED_CODE = -32000  # what the SDK reports when the child process ends
DEFAULT_START_TIMEOUT = 150.0  # an estimate: the connect took 26 to 38 s in the 2.3.2 lab
STDERR_TAIL_LINES = 15


def server_parameters() -> StdioServerParameters:
    """The real server as a child of this process, with this process's environment."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp_server"],
        env=dict(os.environ),
    )


def _leaves(exc):
    if hasattr(exc, "exceptions"):  # an exception group
        for sub in exc.exceptions:
            yield from _leaves(sub)
    else:
        yield exc


def stderr_tail(text: str, lines: int = STDERR_TAIL_LINES) -> str:
    kept = [line for line in text.splitlines() if line.strip()]
    return "\n".join(kept[-lines:])


def translate_failure(
    exc: BaseException, stderr_text: str, start_timeout: float, started: bool
) -> ConsumerError | None:
    """Map what left the client block to a ConsumerError; None means not recognised."""
    leaves = list(_leaves(exc))
    for leaf in leaves:
        if isinstance(leaf, ConsumerError):
            return leaf
    tail = stderr_tail(stderr_text)
    detail = f"\nserver stderr (last lines):\n{tail}" if tail else ""
    for leaf in leaves:
        if isinstance(leaf, MCPError) and leaf.code == CONNECTION_CLOSED_CODE:
            return ServerStartFailed(
                f"the server closed the connection before answering ({leaf}){detail}"
            )
    if not started:
        for leaf in leaves:
            if isinstance(leaf, TimeoutError):
                limit = f"{start_timeout:g}"
                return ConsumerTimeout(f"the server did not start within {limit} s{detail}")
    return None


async def ask_through_server(
    question: str,
    *,
    k: int | None = None,
    doc_type: str | None = None,
    with_hits: bool = False,
    start_timeout: float = DEFAULT_START_TIMEOUT,
    search_timeout: float = DEFAULT_SEARCH_TIMEOUT,
    ask_timeout: float = DEFAULT_ASK_TIMEOUT,
    params: StdioServerParameters | None = None,
) -> ConsumerResult:
    params = params or server_parameters()
    started = False
    with tempfile.TemporaryFile("w+") as log:
        try:
            async with asyncio.timeout(start_timeout) as scope:
                async with Client(stdio_client(params, errlog=log)) as client:
                    scope.reschedule(None)
                    started = True
                    return await run_question(
                        client,
                        question,
                        k=k,
                        doc_type=doc_type,
                        with_hits=with_hits,
                        search_timeout=search_timeout,
                        ask_timeout=ask_timeout,
                    )
        except Exception as exc:
            log.seek(0)
            failure = translate_failure(exc, log.read(), start_timeout, started)
            if failure is None:
                raise
            raise failure from exc
