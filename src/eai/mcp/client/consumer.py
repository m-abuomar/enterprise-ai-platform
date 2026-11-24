"""Consumer of the MCP server's tools (Story 2.3.3).

Runs a fixed sequence over an MCP session: list the tools, then call `ask`. With `with_hits`,
`search` runs between them and its hits (raw vector order) are returned too.
The session is any object with `async list_tools()` and
`async call_tool(name, arguments, *, read_timeout_seconds=None)`, so the unit tests hand in
a fake and nothing here starts a process. This module imports only the SDK's error type:
the server's heavy imports (plugin registrations, embedder) are not needed on this side.

Every failure is raised as a ConsumerError subclass whose exit_code the command line uses.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from mcp import MCPError

SEARCH_TOOL = "search"
ASK_TOOL = "ask"
REQUIRED_TOOLS = (SEARCH_TOOL, ASK_TOOL)

# Code of the MCPError the SDK client raised when a call exceeded read_timeout_seconds
# (observed in the 2.3.2 lab).
TIMEOUT_ERROR_CODE = -32001

# Estimates, not measurements: ask took 82 to 130 s with the real model (2.3.2).
DEFAULT_SEARCH_TIMEOUT = 60.0
DEFAULT_ASK_TIMEOUT = 300.0


class ConsumerError(Exception):
    """Any failure of the run that is not a tool error result; exit code 4."""

    exit_code = 4


class ToolFailed(ConsumerError):
    """The server answered with an error result (is_error true); exit code 1."""

    exit_code = 1


class ServerStartFailed(ConsumerError):
    """The server process died before it answered; exit code 3."""

    exit_code = 3


class ServerUnreachable(ConsumerError):
    """A server that is already running could not be reached over HTTP; exit code 3."""

    exit_code = 3


class ConsumerTimeout(ConsumerError):
    """A call or the connect exceeded its limit; exit code 4."""

    exit_code = 4


class UnexpectedResult(ConsumerError):
    """The server answered, but not with what this consumer relies on; exit code 4."""

    exit_code = 4


@dataclass
class ConsumerResult:
    answer: str
    sources: list[str]
    contexts: list[str]
    hits: list[dict] = field(default_factory=list)


def exception_leaves(exc: BaseException):
    """Yield the exceptions at the bottom of an exception group (exc itself if it is not one).

    An exception that leaves `async with Client(...)` arrives wrapped in exception groups.
    """
    if hasattr(exc, "exceptions"):  # an exception group
        for sub in exc.exceptions:
            yield from exception_leaves(sub)
    else:
        yield exc


def _error_text(result) -> str:
    texts = [getattr(block, "text", "") for block in result.content]
    return "\n".join(t for t in texts if t) or "the tool returned an error with no message"


def _structured(name: str, result) -> dict:
    data = result.structured_content
    if not isinstance(data, dict):
        raise UnexpectedResult(f"{name} returned no structured content")
    return data


async def _call(session, name: str, arguments: dict, timeout: float):
    try:
        result = await session.call_tool(name, arguments, read_timeout_seconds=timeout)
    except MCPError as exc:
        if exc.code == TIMEOUT_ERROR_CODE:
            raise ConsumerTimeout(f"{name} did not answer within {timeout:g} s") from exc
        raise ConsumerError(f"{name}: protocol error {exc.code}: {exc}") from exc
    if result.is_error:
        raise ToolFailed(_error_text(result))
    return result


async def run_question(
    session,
    question: str,
    *,
    k: int | None = None,
    doc_type: str | None = None,
    with_hits: bool = False,
    search_timeout: float = DEFAULT_SEARCH_TIMEOUT,
    ask_timeout: float = DEFAULT_ASK_TIMEOUT,
) -> ConsumerResult:
    """list_tools, then ask; with with_hits, search runs between them and its hits are kept.

    The answer, sources and contexts always come from ask. k and doc_type are left out of the
    arguments when None (the server rejects an empty doc_type; omitting it means the whole
    corpus).
    """
    listed = await session.list_tools()
    offered = {tool.name for tool in listed.tools}
    required = REQUIRED_TOOLS if with_hits else (ASK_TOOL,)
    missing = [name for name in required if name not in offered]
    if missing:
        raise UnexpectedResult("the server does not offer: " + ", ".join(missing))

    options: dict = {}
    if k is not None:
        options["k"] = k
    if doc_type is not None:
        options["doc_type"] = doc_type

    hits: list[dict] = []
    if with_hits:
        searched = await _call(session, SEARCH_TOOL, {"query": question, **options}, search_timeout)
        found = _structured(SEARCH_TOOL, searched).get("result")
        if not isinstance(found, list):
            raise UnexpectedResult("search returned no result list")
        hits = found

    asked = await _call(session, ASK_TOOL, {"question": question, **options}, ask_timeout)
    data = _structured(ASK_TOOL, asked)
    try:
        answer = data["answer"]
        sources = list(data["sources"])
        contexts = list(data["contexts"])
    except (KeyError, TypeError) as exc:
        raise UnexpectedResult("ask returned no answer, sources or contexts") from exc
    if not isinstance(answer, str):
        raise UnexpectedResult("ask returned an answer that is not text")
    return ConsumerResult(answer=answer, sources=sources, contexts=contexts, hits=hits)
