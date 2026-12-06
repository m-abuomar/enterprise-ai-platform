"""python -m eai.mcp.client (--question "..." | --list-resources | --read-resource URI) [options]

Starts the MCP server over stdio, or with --url connects to one that is already running
over streamable HTTP. With --question it asks one question through the server's tools and
prints the answer and the source names ([--k N] [--doc-type T] [--show-hits]). With
--list-resources it prints the resource URIs and URI templates the server offers. With
--read-resource URI it prints the text the server returns for that URI. The result goes to
stdout, errors to stderr.

Exit codes: 0 success; 1 the server returned a tool error or rejected a resource URI (its
message is printed);
2 bad arguments (argparse); 3 the server failed to start or closed the connection (its
stderr is shown) or, with --url, could not be reached; 4 a timeout, an unexpected result or any
other exception (one Error line instead of a traceback; Ctrl+C is not caught).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

# Importing the connections package registers every connection (stdio, http).
import eai.mcp.client.transport.connections  # noqa: F401
from eai.mcp.client.consumer import (
    DEFAULT_ASK_TIMEOUT,
    DEFAULT_RESOURCE_TIMEOUT,
    DEFAULT_SEARCH_TIMEOUT,
    ConsumerError,
    ConsumerResult,
    ResourceListing,
    exception_leaves,
)
from eai.mcp.client.transport.base import DEFAULT_START_TIMEOUT, get_connection


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m eai.mcp.client",
        description="Ask one question through the EAI MCP server's tools, "
        "or list and read its resources.",
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--question", default=None, help="ask this question (needs the tools)")
    what.add_argument(
        "--list-resources",
        action="store_true",
        help="print the resource URIs and URI templates the server offers",
    )
    what.add_argument(
        "--read-resource",
        metavar="URI",
        default=None,
        help="print the text the server returns for this URI, for example eai://sources",
    )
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
    parser.add_argument(
        "--resource-timeout",
        type=float,
        default=DEFAULT_RESOURCE_TIMEOUT,
        help="limit in seconds for each resource call (--list-resources, --read-resource)",
    )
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


def format_listing(listing: ResourceListing) -> str:
    lines: list[str] = []
    for title, items in (
        ("Resources", listing.resources),
        ("Resource templates", listing.templates),
    ):
        if items:
            lines.append(f"{title}:")
            lines.extend(f"- {item}" for item in items)
        else:
            lines.append(f"{title}: (none)")
    return "\n".join(lines) + "\n"


def with_newline(text: str) -> str:
    return text if text.endswith("\n") else text + "\n"


def main(argv: list[str] | None = None, connection_getter=get_connection) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.question is None and (
        args.k is not None or args.doc_type is not None or args.show_hits
    ):
        parser.error("--k, --doc-type and --show-hits go with --question")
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
            connection = connection_getter("http", url=args.url)
        else:
            connection = connection_getter("stdio")
        if args.list_resources:
            listing = asyncio.run(
                connection.list_resources(
                    start_timeout=args.start_timeout, resource_timeout=args.resource_timeout
                )
            )
            output = format_listing(listing)
        elif args.read_resource is not None:
            text = asyncio.run(
                connection.read_resource(
                    args.read_resource,
                    start_timeout=args.start_timeout,
                    resource_timeout=args.resource_timeout,
                )
            )
            output = with_newline(text)
        else:
            result = asyncio.run(connection.ask(args.question, **options))
            output = format_result(result, args.show_hits)
    except ConsumerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.exit_code
    except Exception as exc:
        # Not mapped by a transport module: name the exceptions at the bottom of any group.
        text = "; ".join(f"{type(leaf).__name__}: {leaf}" for leaf in exception_leaves(exc))
        print(f"Error: {text}", file=sys.stderr)
        return 4
    print(output, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
