"""The MCP server: tool registration and the command line (Story 2.2.3).

No `from __future__ import annotations` here on purpose: the SDK reads the tool's
annotations to build its schema, and the Lab ran with real (not string) annotations.

stdio carries the protocol on stdout, so logging goes to stderr and nothing prints.
"""

import argparse
import logging
import sys

from mcp.server import MCPServer

from eai.mcp_server import SERVER_NAME, __version__
from eai.mcp_server.context import build_context
from eai.mcp_server.tools import Hit, run_search

DEFAULT_PORT = 3001  # not 8000 (app) or 8001 (Chroma) in this setup

log = logging.getLogger("eai.mcp_server")


def create_server(context) -> MCPServer:
    """Register the tools over an already-built context."""
    server = MCPServer(SERVER_NAME, version=__version__)

    @server.tool()
    def search(query: str, k: int | None = None, doc_type: str | None = None) -> list[Hit]:
        """Nearest chunks for a query, in raw vector-distance order.

        No reranking and no generation. k defaults to the configured top_k and may not
        exceed the configured max_results. doc_type is 'primary', 'meta' or omitted
        (whole corpus).
        """
        return run_search(context, query, k, doc_type)

    return server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m eai.mcp_server", description="EAI MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="streamable-http only")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    log.info("starting transport=%s", args.transport)
    try:
        context = build_context()
    except Exception as exc:
        log.error("cannot start: %s: %s", type(exc).__name__, exc)
        return 1
    server = create_server(context)
    try:
        if args.transport == "stdio":
            server.run()
        else:
            server.run(transport="streamable-http", port=args.port)
    except KeyboardInterrupt:
        log.info("stopped by Ctrl+C")
    return 0
