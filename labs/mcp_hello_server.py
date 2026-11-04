"""Hello MCP server (Story 2.1.4): one tool, one templated resource, one error case.

stdio carries the protocol on stdout, so nothing here may print to stdout.
Logs go to stderr.
"""

import argparse
import logging
import sys

from mcp.server import MCPServer

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
log = logging.getLogger("mcp_hello_server")

mcp = MCPServer("hello")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@mcp.tool()
def fail() -> str:
    """Always raises, to show how the SDK reports a failing tool."""
    raise ValueError("deliberate failure from the hello server")


@mcp.resource("greeting://{name}")
def greeting(name: str) -> str:
    """Return a greeting for the given name."""
    return f"Hello, {name}!"


def main() -> None:
    parser = argparse.ArgumentParser(description="Hello MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--port", type=int, default=3001)
    args = parser.parse_args()
    log.info("starting transport=%s", args.transport)
    try:
        if args.transport == "stdio":
            mcp.run()
        else:
            mcp.run(transport="streamable-http", port=args.port)
    except KeyboardInterrupt:
        log.info("stopped by Ctrl+C")


if __name__ == "__main__":
    main()
