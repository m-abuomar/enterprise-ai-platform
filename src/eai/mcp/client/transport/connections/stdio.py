"""Reach the real MCP server over stdio, as a child process (Story 2.3.3; a Connection in 2.3.7).

The server is started as a child process with this process's environment, so
EAI_MCP_COLLECTION, OLLAMA_HOST, the Chroma address and PYTHONPATH reach it as they are.
The SDK reports a server that dies as only `Connection closed`, so the child's stderr is
captured in a temporary file (stdio_client's errlog) and its last lines are added to the error.

The start limit covers only the connect (the server needed 24 to 38 s in the 2.3.2 lab); once
the session is up it is switched off and each call has its own read timeout. Connection.ask in
transport/base.py does both. An exception that leaves `async with Client(...)` arrives wrapped
in exception groups, so the leaves are flattened before they are mapped.

open_client() keeps the captured stderr on the instance as stderr_text when it ends, so
map_leaves() can add it to the error. One instance serves one call.
"""

from __future__ import annotations

import os
import sys
import tempfile
from contextlib import asynccontextmanager

from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from eai.mcp.client.consumer import ConsumerError, ConsumerTimeout, ServerStartFailed
from eai.mcp.client.transport.base import MCP_CONNECTIONS, Connection

CONNECTION_CLOSED_CODE = -32000  # what the SDK reports when the child process ends
STDERR_TAIL_LINES = 15


def server_parameters() -> StdioServerParameters:
    """The real server as a child of this process, with this process's environment."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp.server"],
        env=dict(os.environ),
    )


def stderr_tail(text: str, lines: int = STDERR_TAIL_LINES) -> str:
    kept = [line for line in text.splitlines() if line.strip()]
    return "\n".join(kept[-lines:])


@MCP_CONNECTIONS.register("stdio")
class StdioConnection(Connection):
    """Starts the server as a child process and talks to it over its standard streams."""

    def __init__(self, params: StdioServerParameters | None = None):
        self.params = params or server_parameters()
        self.stderr_text = ""

    @asynccontextmanager
    async def open_client(self):
        self.stderr_text = ""
        with tempfile.TemporaryFile("w+") as log:
            try:
                async with Client(stdio_client(self.params, errlog=log)) as client:
                    yield client
            finally:
                log.seek(0)
                self.stderr_text = log.read()

    def map_leaves(
        self, leaves: list[BaseException], start_timeout: float, started: bool
    ) -> ConsumerError | None:
        tail = stderr_tail(self.stderr_text)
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
