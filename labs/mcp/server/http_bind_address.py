"""Throwaway lab server for Story 2.3.2: the real MCP server over streamable HTTP with a
chosen bind address. It does what a --host argument in main() would do, without touching
src/: build the context, create the server, run it with host and port.

Run in a one-off container (see the Jira task for the exact command):
  python labs/mcp/server/http_bind_address.py --host 127.0.0.1 --port 3001
Point it at a collection with EAI_MCP_COLLECTION. Single use; nothing here is merged.
"""

import argparse
import logging
import sys

from eai.mcp.server.app import create_server
from eai.mcp.server.context import build_context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3001)
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    server = create_server(build_context())
    server.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
