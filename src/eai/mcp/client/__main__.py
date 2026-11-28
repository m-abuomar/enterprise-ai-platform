"""python -m eai.mcp.client --question "..." [--k N] [--doc-type T] [--show-hits] [timeouts]

Starts the MCP server over stdio, or with --url connects to one that is already running
over streamable HTTP, asks one question through its tools and prints the answer and the
source names. The result goes to stdout, errors to stderr.

Exit codes: 0 success; 1 the server returned a tool error (its message is printed);
2 bad arguments (argparse); 3 the server failed to start or closed the connection (its
stderr is shown) or, with --url, could not be reached; 4 a timeout, an unexpected result or any
other exception (one Error line instead of a traceback; Ctrl+C is not caught).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

# Importing the connections package registers every connection (stdio, ...).
import eai.mcp.client.transport.connections  # noqa: F401
from eai.mcp.client.consumer import (
    DEFAULT_ASK_TIMEOUT,
    DEFAULT_SEARCH_TIMEOUT,
    ConsumerError,
    ConsumerResult,
    exception_leaves,
)
from eai.mcp.client.streamable_http import ask_through_http
from eai.mcp.client.transport.base import DEFAULT_START_TIMEOUT, get_connection


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m eai.mcp.client",
        description="Ask one question through the EAI MCP server's tools.",
    )
    parser.add_argument("--question", required=True)
    parser.add_argument("--k", type=int, default=None, help="chunks to use (server default)")
    parser.add_argument(
        "--doc-type",
        default=None,
        help="primary or meta; omit for the whole corpus (the server checks the value)",
    )
    parser.add_argument(
        "--show-hits",
        action="store_true",
        help="also call search and print its hits in raw vector order",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="connect to a server that is already running (streamable HTTP, for example "
        "http://127.0.0.1:3001/mcp) instead of starting one over stdio",
    )
    parser.add_argument("--start-timeout", type=float, default=DEFAULT_START_TIMEOUT)
    parser.add_argument("--search-timeout", type=float, default=DEFAULT_SEARCH_TIMEOUT)
    parser.add_argument("--ask-timeout", type=float, default=DEFAULT_ASK_TIMEOUT)
    return parser


def unique_in_order(names: list[str]) -> list[str]:
    seen: list[str] = []
    for name in names:
        if name not in seen:
            seen.append(name)
    return seen


def format_result(result: ConsumerResult, show_hits: bool = False) -> str:
    lines = [result.answer, ""]
    names = unique_in_order(result.sources)
    if names:
        lines.append("Sources:")
        lines.extend(f"- {name}" for name in names)
    else:
        lines.append("Sources: (none)")
    if show_hits:
        lines += ["", "Search hits (raw vector order):"]
        for hit in result.hits:
            source = hit.get("source", "?")
            index = hit.get("chunk_index", "?")
            distance = float(hit.get("distance", float("nan")))
            lines.append(f"- {source} chunk {index} distance {distance:.4f}")
    return "\n".join(lines) + "\n"


def main(
    argv: list[str] | None = None,
    connection_getter=get_connection,
    http_runner=ask_through_http,
) -> int:
    args = build_parser().parse_args(argv)
    options = {
        "k": args.k,
        "doc_type": args.doc_type,
        "with_hits": args.show_hits,
        "start_timeout": args.start_timeout,
        "search_timeout": args.search_timeout,
        "ask_timeout": args.ask_timeout,
    }
    try:
        if args.url is not None:
            running = http_runner(args.question, args.url, **options)
        else:
            running = connection_getter("stdio").ask(args.question, **options)
        result = asyncio.run(running)
    except ConsumerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.exit_code
    except Exception as exc:
        # Not mapped by a transport module: name the exceptions at the bottom of any group.
        text = "; ".join(f"{type(leaf).__name__}: {leaf}" for leaf in exception_leaves(exc))
        print(f"Error: {text}", file=sys.stderr)
        return 4
    print(format_result(result, args.show_hits), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
