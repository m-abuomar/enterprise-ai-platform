"""Reach an MCP server that is already running, over streamable HTTP (2.3.4; a Connection in 2.3.7).

Unlike stdio.py, nothing is started here: the server is reached at a URL, for example
http://127.0.0.1:3001/mcp for the app container's published port. `Client(url)` picks the
streamable HTTP transport from the string. In the 2.3.4 probe a closed port and an unknown host
both raised httpx2.ConnectError within 0.3 s, so the connect fails fast and the start limit
(Connection.ask in transport/base.py) only guards a server that accepts the connection and
never answers. With the server stopped but its port still published by Docker, the connection
is accepted and then dropped, and the client raised httpx2.ReadError (observed). ConnectError
and ReadError both sit under httpx2.NetworkError, which is what is mapped, so WriteError and
CloseError are covered too (from the class tree, not observed). RemoteProtocolError, the httpx2
timeouts and other HTTP failures (a wrong path, a server that is not MCP) are not mapped.
"""

from __future__ import annotations

import httpx2
from mcp import Client

from eai.mcp.client.consumer import ConsumerError, ConsumerTimeout, ServerUnreachable
from eai.mcp.client.transport.base import MCP_CONNECTIONS, Connection


@MCP_CONNECTIONS.register("http")
class HttpConnection(Connection):
    """Connects to a server that is already running at `url`."""

    def __init__(self, url: str):
        self.url = url

    def open_client(self):
        return Client(self.url)

    def map_leaves(
        self, leaves: list[BaseException], start_timeout: float, started: bool
    ) -> ConsumerError | None:
        for leaf in leaves:
            if isinstance(leaf, httpx2.NetworkError):
                refused = isinstance(leaf, httpx2.ConnectError) and not started
                what = "could not connect to" if refused else "lost the connection to"
                return ServerUnreachable(f"{what} {self.url} ({type(leaf).__name__}: {leaf})")
        if not started:
            for leaf in leaves:
                if isinstance(leaf, TimeoutError):
                    limit = f"{start_timeout:g}"
                    return ConsumerTimeout(f"no answer from {self.url} within {limit} s")
        return None
