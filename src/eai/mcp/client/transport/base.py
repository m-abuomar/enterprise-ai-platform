"""How the MCP consumer reaches the server: the Connection base class and its registry (2.3.7).

Same self-registering pattern as the other plugin domains (for example eai/llm/base.py): a
connection class is decorated with @register_connection("<name>") and found with
get_connection("<name>", **settings). The plugin modules live in the `connections` package
beside this module; importing that package registers them. Nothing here imports a plugin, so
this module and consumer.py stay light (no chromadb, sentence_transformers or torch).

A Connection holds what is the same for every way of reaching the server: the start-timeout
scope, the call to run_question and the translation of a failure. A plugin supplies only what
differs, two hooks:

- open_client(): an async context manager that yields the MCP client (the object run_question
  takes as its session).
- map_leaves(leaves, start_timeout, started): map the exceptions at the bottom of whatever left
  the client block to a ConsumerError, or return None when they are not recognised.

One instance serves one call to ask(), list_resources() or read_resource().
"""

from __future__ import annotations

import asyncio

from eai.mcp.client import consumer
from eai.mcp.client.consumer import (
    DEFAULT_ASK_TIMEOUT,
    DEFAULT_RESOURCE_TIMEOUT,
    DEFAULT_SEARCH_TIMEOUT,
    ConsumerError,
    ConsumerResult,
    ResourceListing,
    exception_leaves,
    run_question,
)

DEFAULT_START_TIMEOUT = 150.0  # an estimate: the connect took 26 to 38 s in the 2.3.2 lab


class Connection:
    """One way of reaching the MCP server; plugins subclass it and register under a name."""

    def open_client(self):
        """Return an async context manager that yields the connected MCP client."""
        raise NotImplementedError

    def map_leaves(
        self, leaves: list[BaseException], start_timeout: float, started: bool
    ) -> ConsumerError | None:
        """Map the exceptions at the bottom of a failure to a ConsumerError; None = not known."""
        raise NotImplementedError

    def translate_failure(
        self, exc: BaseException, start_timeout: float, started: bool
    ) -> ConsumerError | None:
        """Map what left the client block to a ConsumerError; None means not recognised.

        A ConsumerError that is already among the leaves is returned as it is.
        """
        leaves = list(exception_leaves(exc))
        for leaf in leaves:
            if isinstance(leaf, ConsumerError):
                return leaf
        return self.map_leaves(leaves, start_timeout, started)

    async def ask(
        self,
        question: str,
        *,
        k: int | None = None,
        doc_type: str | None = None,
        with_hits: bool = False,
        start_timeout: float = DEFAULT_START_TIMEOUT,
        search_timeout: float = DEFAULT_SEARCH_TIMEOUT,
        ask_timeout: float = DEFAULT_ASK_TIMEOUT,
    ) -> ConsumerResult:
        """Open the client, run the question, and turn a known failure into a ConsumerError.

        The start limit covers only opening the client; once the session is up it is switched
        off and each call has its own read timeout.
        """
        return await self._run(
            lambda client: run_question(
                client,
                question,
                k=k,
                doc_type=doc_type,
                with_hits=with_hits,
                search_timeout=search_timeout,
                ask_timeout=ask_timeout,
            ),
            start_timeout,
        )

    async def list_resources(
        self,
        *,
        start_timeout: float = DEFAULT_START_TIMEOUT,
        resource_timeout: float = DEFAULT_RESOURCE_TIMEOUT,
    ) -> ResourceListing:
        """Open the client and list the resource URIs and URI templates the server offers."""
        return await self._run(
            lambda client: consumer.list_resources(client, timeout=resource_timeout),
            start_timeout,
        )

    async def read_resource(
        self,
        uri: str,
        *,
        start_timeout: float = DEFAULT_START_TIMEOUT,
        resource_timeout: float = DEFAULT_RESOURCE_TIMEOUT,
    ) -> str:
        """Open the client and return the text of one resource."""
        return await self._run(
            lambda client: consumer.read_resource(client, uri, timeout=resource_timeout),
            start_timeout,
        )

    async def _run(self, operation, start_timeout: float):
        """Open the client, run operation(client), map a known failure to a ConsumerError.

        The start limit covers only opening the client; once the session is up it is switched
        off and each call has its own limit.
        """
        started = False
        try:
            async with asyncio.timeout(start_timeout) as scope:
                async with self.open_client() as client:
                    scope.reschedule(None)
                    started = True
                    return await operation(client)
        except Exception as exc:
            failure = self.translate_failure(exc, start_timeout, started)
            if failure is None:
                raise
            raise failure from exc


_REGISTRY: dict[str, type[Connection]] = {}


def register_connection(name: str):
    def decorator(cls):
        if name in _REGISTRY:
            raise ValueError(f"Connection '{name}' is already registered")
        _REGISTRY[name] = cls
        return cls

    return decorator


def get_connection(name: str, **settings) -> Connection:
    if name not in _REGISTRY:
        raise ValueError(f"Unknown connection '{name}'. Available: {list(_REGISTRY)}")
    return _REGISTRY[name](**settings)
