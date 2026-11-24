"""Run the consumer against an MCP server that is already running, over streamable HTTP (2.3.4).

Unlike stdio.py, nothing is started here: the server is reached at a URL, for example
http://127.0.0.1:3001/mcp for the app container's published port. `Client(url)` picks the
streamable HTTP transport from the string. In the 2.3.4 probe a closed port and an unknown host
both raised httpx2.ConnectError within 0.3 s, so the connect fails fast and the start limit
below only guards a server that accepts the connection and never answers. With the server
stopped but its port still published by Docker, the connection is accepted and then dropped,
and the client raised httpx2.ReadError (observed). ConnectError and ReadError both sit under
httpx2.NetworkError, which is what is mapped, so WriteError and CloseError are covered too
(from the class tree, not observed). RemoteProtocolError, the httpx2 timeouts and other HTTP
failures (a wrong path, a server that is not MCP) are not mapped.
"""

from __future__ import annotations

import asyncio

import httpx2
from mcp import Client

from eai.mcp_client.consumer import (
    DEFAULT_ASK_TIMEOUT,
    DEFAULT_SEARCH_TIMEOUT,
    ConsumerError,
    ConsumerResult,
    ConsumerTimeout,
    ServerUnreachable,
    exception_leaves,
    run_question,
)
from eai.mcp_client.stdio import DEFAULT_START_TIMEOUT


def translate_failure(
    exc: BaseException, url: str, start_timeout: float, started: bool
) -> ConsumerError | None:
    """Map what left the client block to a ConsumerError; None means not recognised."""
    leaves = list(exception_leaves(exc))
    for leaf in leaves:
        if isinstance(leaf, ConsumerError):
            return leaf
    for leaf in leaves:
        if isinstance(leaf, httpx2.NetworkError):
            refused = isinstance(leaf, httpx2.ConnectError) and not started
            what = "could not connect to" if refused else "lost the connection to"
            return ServerUnreachable(f"{what} {url} ({type(leaf).__name__}: {leaf})")
    if not started:
        for leaf in leaves:
            if isinstance(leaf, TimeoutError):
                return ConsumerTimeout(f"no answer from {url} within {start_timeout:g} s")
    return None


async def ask_through_streamable_http(
    question: str,
    url: str,
    *,
    k: int | None = None,
    doc_type: str | None = None,
    with_hits: bool = False,
    start_timeout: float = DEFAULT_START_TIMEOUT,
    search_timeout: float = DEFAULT_SEARCH_TIMEOUT,
    ask_timeout: float = DEFAULT_ASK_TIMEOUT,
) -> ConsumerResult:
    started = False
    try:
        async with asyncio.timeout(start_timeout) as scope:
            async with Client(url) as client:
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
        failure = translate_failure(exc, url, start_timeout, started)
        if failure is None:
            raise
        raise failure from exc
