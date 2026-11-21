"""python -m eai.mcp_client --question "..." [--k N] [--doc-type T] [--show-hits] [timeouts]

Starts the MCP server over stdio, asks one question through its tools and prints the answer
and the source names. The result goes to stdout, errors to stderr.

Exit codes: 0 success; 1 the server returned a tool error (its message is printed);
2 bad arguments (argparse); 3 the server failed to start or closed the connection (the
server's stderr is shown); 4 a timeout or an unexpected result.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from eai.mcp_client.consumer import (
    DEFAULT_ASK_TIMEOUT,
    DEFAULT_SEARCH_TIMEOUT,
    ConsumerError,
    ConsumerResult,
)
from eai.mcp_client.stdio import DEFAULT_START_TIMEOUT, ask_through_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m eai.mcp_client",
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


def main(argv: list[str] | None = None, runner=ask_through_server) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = asyncio.run(
            runner(
                args.question,
                k=args.k,
                doc_type=args.doc_type,
                with_hits=args.show_hits,
                start_timeout=args.start_timeout,
                search_timeout=args.search_timeout,
                ask_timeout=args.ask_timeout,
            )
        )
    except ConsumerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.exit_code
    print(format_result(result, args.show_hits), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
