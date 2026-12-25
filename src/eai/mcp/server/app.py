"""The MCP server: tool registration and the command line (Story 2.2.3).

No `from __future__ import annotations` here on purpose: the SDK reads the tool's
annotations to build its schema, and the Lab ran with real (not string) annotations.

stdio carries the protocol on stdout, so logging goes to stderr and nothing prints.
"""

import argparse
import logging
import math
import os
import sys
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from eai.mcp.server import SERVER_NAME, __version__, resources, tools
from eai.mcp.server.call_limit import CallLimiter, Limits
from eai.mcp.server.context import PendingContext, build_context

DEFAULT_PORT = 3001  # not 8000 (app) or 8001 (Chroma) in this setup
DEFAULT_HOST = "127.0.0.1"  # loopback; inside a container a published port needs 0.0.0.0
DEFAULT_SETUP_WAIT = 600.0  # seconds a call waits for the set-up
# Limits per tool. All are chosen, not measured. A time limit includes the wait in the queue
# and, for an early call, the set-up; it has to stay under the client's own ask timeout
# (300 s) so the client sees the server's error. One running call each, for a small VM.
ASK_LIMITS = Limits(time_limit=240.0, max_running=1, max_waiting=3)
SEARCH_LIMITS = Limits(time_limit=240.0, max_running=1, max_waiting=10)

# Host and Origin names the server accepts over streamable-http, whatever --host says.
# The SDK turns this check on by itself only for a loopback bind, so a 0.0.0.0 bind
# (needed inside a container) answered any Host (measured in 2.6.2). The server is
# published on 127.0.0.1 only and reached through an SSH tunnel, so loopback names are
# the only legitimate ones. Fixed on purpose: no flag until a real hostname needs one.
ALLOWED_HOSTS = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
ALLOWED_ORIGINS = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]

log = logging.getLogger("eai.mcp.server")


def transport_security() -> TransportSecuritySettings:
    """The Host and Origin check, on for every bind address."""
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(ALLOWED_HOSTS),
        allowed_origins=list(ALLOWED_ORIGINS),
    )


def create_server(
    context,
    ask_limits: Limits = ASK_LIMITS,
    search_limits: Limits = SEARCH_LIMITS,
) -> MCPServer:
    """Register the tools and the resources over an already-built context."""
    server = MCPServer(SERVER_NAME, version=__version__)
    ask_limiter = CallLimiter("ask", ask_limits)
    search_limiter = CallLimiter("search", search_limits)

    @server.tool()
    async def search(
        query: str, k: int | None = None, doc_type: str | None = None
    ) -> list[tools.Hit]:
        """Nearest chunks for a query, in raw vector-distance order.

        No reranking and no generation. k defaults to the configured top_k and may not
        exceed the configured max_results. doc_type is 'primary', 'meta' or omitted
        (whole corpus).
        """
        return await search_limiter.run(tools.run_search, context, query, k, doc_type)

    @server.tool()
    async def ask(
        question: str, k: int | None = None, doc_type: str | None = None
    ) -> tools.AskResult:
        """Answer a question through the RAG pipeline: retrieval, rerank, generation.

        Unlike search, the sources follow the pipeline's own order (reranked when the reranker
        is enabled in config) and are not deduplicated. Slower than search: it may load a
        reranker and it calls the language model. k defaults to the configured top_k and may
        not exceed the configured max_results. doc_type is 'primary', 'meta' or omitted
        (whole corpus).
        """
        return await ask_limiter.run(tools.run_ask, context, question, k, doc_type)

    @server.resource("eai://sources", mime_type=resources.MIME_TYPE)
    def sources_all() -> str:
        """All sources, sorted by name, each with its doc_type and chunk_count."""
        return resources.list_sources(context)

    @server.resource("eai://sources/type/{doc_type}", mime_type=resources.MIME_TYPE)
    def sources_by_type(doc_type: str) -> str:
        """Sources under one doc_type ('primary' or 'meta'), with chunk_count."""
        return resources.list_sources(context, doc_type)

    @server.resource("eai://sources/source/{source}", mime_type=resources.MIME_TYPE)
    def source_info(source: str) -> str:
        """One source: its doc_type and chunk_count."""
        return resources.get_source_info(context, source)

    @server.resource("eai://chunks", mime_type=resources.MIME_TYPE)
    def chunks_all() -> str:
        """All chunks with their text, ordered by source and chunk_index. Not paginated."""
        return resources.list_chunks(context)

    @server.resource("eai://chunks/type/{doc_type}", mime_type=resources.MIME_TYPE)
    def chunks_by_type(doc_type: str) -> str:
        """All chunks under one doc_type ('primary' or 'meta')."""
        return resources.list_chunks(context, doc_type)

    @server.resource("eai://chunks/source/{source}", mime_type=resources.MIME_TYPE)
    def chunks_by_source(source: str) -> str:
        """All chunks of one source, in chunk_index order."""
        return resources.get_source_chunks(context, source)

    @server.resource("eai://chunks/source/{source}/{chunk_index}", mime_type=resources.MIME_TYPE)
    def chunk_by_index(source: str, chunk_index: str) -> str:
        """One chunk, by source and chunk_index."""
        return resources.get_chunk_at(context, source, chunk_index)

    @server.resource("eai://chunks/chunk/{chunk_id}", mime_type=resources.MIME_TYPE)
    def chunk_by_id(chunk_id: str) -> str:
        """One chunk, by its id."""
        return resources.get_chunk_by_id(context, chunk_id)

    return server


def setup_wait_seconds(value: str) -> float:
    """--setup-wait: 0 or a positive, finite number of seconds."""
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if not math.isfinite(seconds) or seconds < 0:
        raise argparse.ArgumentTypeError(
            f"must be 0 or a positive number of seconds, got {value!r}"
        )
    return seconds


def time_limit_seconds(value: str) -> float:
    """--ask-time-limit and --search-time-limit: a positive, finite number of seconds."""
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive number of seconds, got {value!r}")
    return seconds


def whole_number(minimum: int):
    """An argparse type for a whole number of at least `minimum`."""

    def parse(value: str) -> int:
        try:
            count = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a whole number: {value!r}") from None
        if count < minimum:
            raise argparse.ArgumentTypeError(f"must be {minimum} or more, got {value!r}")
        return count

    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m eai.mcp.server", description="EAI MCP server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="streamable-http only")
    parser.add_argument(
        "--host", default=DEFAULT_HOST, help="streamable-http only: the address to bind"
    )
    parser.add_argument(
        "--setup-wait",
        type=setup_wait_seconds,
        default=DEFAULT_SETUP_WAIT,
        metavar="SECONDS",
        help=(
            "how long a call waits for the server set-up to finish before it fails "
            f"(default {DEFAULT_SETUP_WAIT:g}); 0 fails at once while the set-up is running"
        ),
    )
    for tool, limits in (("ask", ASK_LIMITS), ("search", SEARCH_LIMITS)):
        parser.add_argument(
            f"--{tool}-time-limit",
            type=time_limit_seconds,
            default=limits.time_limit,
            metavar="SECONDS",
            help=(
                f"how long one {tool} may take, waiting included, before the client gets an "
                f"error (default {limits.time_limit:g}); the work may still run on in the server"
            ),
        )
        parser.add_argument(
            f"--{tool}-max-running",
            type=whole_number(1),
            default=limits.max_running,
            metavar="N",
            help=f"how many {tool} calls run at once (default {limits.max_running})",
        )
        parser.add_argument(
            f"--{tool}-max-waiting",
            type=whole_number(0),
            default=limits.max_waiting,
            metavar="N",
            help=(
                f"how many {tool} calls may wait for a place (default {limits.max_waiting}); "
                "0 refuses at once when all places are taken"
            ),
        )
    parser.add_argument(
        "--ready-file",
        type=Path,
        metavar="PATH",
        help=(
            "a file that exists only once the set-up has succeeded, for a healthcheck; "
            "removed at start"
        ),
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help=(
            "set HF_HUB_OFFLINE=1 in this server process: models load only from the local "
            "cache and are never downloaded, so a model missing from the cache makes the "
            "set-up fail"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    log.info("starting transport=%s", args.transport)
    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        log.info("offline mode on: HF_HUB_OFFLINE=1, models load from the cache only")
    on_ready = None
    if args.ready_file:
        args.ready_file.unlink(missing_ok=True)  # left over from the run before a restart
        on_ready = args.ready_file.touch
    context = PendingContext(build_context, args.setup_wait, on_ready=on_ready)
    server = create_server(
        context,
        ask_limits=Limits(args.ask_time_limit, args.ask_max_running, args.ask_max_waiting),
        search_limits=Limits(
            args.search_time_limit, args.search_max_running, args.search_max_waiting
        ),
    )
    try:
        if args.transport == "stdio":
            server.run()
        else:
            server.run(
                transport="streamable-http",
                host=args.host,
                port=args.port,
                transport_security=transport_security(),
            )
    except KeyboardInterrupt:
        log.info("stopped by Ctrl+C")
    return 0
