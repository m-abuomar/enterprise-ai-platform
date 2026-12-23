"""Throwaway lab server for Story 2.6.2 item 3: does a client disconnect cancel the handler?

It registers one tool named `ask` (the real client calls that name) that only waits and
logs, with a timestamp on every line. Two modes:
  --mode async  an async tool; logs when it is cancelled or when it finishes.
  --mode sync   a plain def tool, which the SDK runs in a worker thread like run_ask;
                logs a tick every second and when it finishes. A cancel cannot stop a
                thread, so ticks after the client left mean the work went on.

Run in the app container (nothing under src/ changes):
  python labs/mcp/server/mcp_disconnect_lab.py --mode async --port 3011
Then run the real client from a second terminal with --ask-timeout 1.
Kept as a record of the 2.6.2 measurement; not part of the package or the tests.
"""

import argparse
import logging
import sys
import time

import anyio
from mcp.server import MCPServer

log = logging.getLogger("disconnect_lab")


def register_async(server, work):
    @server.tool()
    async def ask(question: str, k: int | None = None, doc_type: str | None = None) -> str:
        """Wait for the configured number of seconds and log how it ended."""
        start = time.monotonic()
        log.info("ASYNC ask started (work %s s)", work)
        try:
            await anyio.sleep(work)
        except anyio.get_cancelled_exc_class():
            log.info("ASYNC ask CANCELLED after %.2f s", time.monotonic() - start)
            raise
        log.info("ASYNC ask finished after %.2f s", time.monotonic() - start)
        return "done"


def register_sync(server, work):
    @server.tool()
    def ask(question: str, k: int | None = None, doc_type: str | None = None) -> str:
        """Block a worker thread for the configured number of seconds, one tick a second."""
        start = time.monotonic()
        log.info("SYNC ask started (work %s s)", work)
        for i in range(work):
            time.sleep(1)
            log.info("SYNC ask tick %s/%s", i + 1, work)
        log.info("SYNC ask finished after %.2f s", time.monotonic() - start)
        return "done"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["async", "sync"], required=True)
    parser.add_argument("--work", type=int, default=20, help="seconds the ask takes")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3011)
    args = parser.parse_args()
    logging.Formatter.default_msec_format = "%s.%03d"
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(message)s")
    server = MCPServer("disconnect-lab", version="0.0.0")
    if args.mode == "async":
        register_async(server, args.work)
    else:
        register_sync(server, args.work)
    server.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
