"""Server setup for the MCP server (Story 2.2.3).

build_context() builds config, embedder, adapter and LLM provider once, in the order
eai.scripts.rag.rag_query uses. The heavy imports live inside it, so importing this module
(and pytest collection) loads nothing heavy and builds nothing. Start-up took 36 to 37 s
in the 2.2.2 Lab, mostly imports and the embedder, so it must not run per call.

stdio carries the protocol on stdout: log to stderr only (configured in server.main).

PendingContext (Story 2.4.4) runs build_context() in a background thread, so the server can
answer server/discover before the set-up has finished: see app.main and --setup-wait.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Any

log = logging.getLogger("eai.mcp.server")

COLLECTION_ENV = "EAI_MCP_COLLECTION"


@dataclass
class ServerContext:
    config: Any
    adapter: Any
    llm: Any
    pipeline: Any


def _timed(name, fn):
    start = time.perf_counter()
    value = fn()
    log.info("setup %s: %.2f s", name, time.perf_counter() - start)
    return value


def collection_override(environ=None) -> str | None:
    """EAI_MCP_COLLECTION names another Chroma collection (a hook for tests); unset or
    blank means the production collection."""
    environ = os.environ if environ is None else environ
    value = environ.get(COLLECTION_ENV, "").strip()
    return value or None


def _check_collection(config, collection_name: str) -> None:
    """Fail before connect() if the Chroma collection is missing: connect() calls
    get_or_create_collection, which would create an empty one and hide the problem.
    get_collection raises and creates nothing."""
    if config.vector_db != "chroma":
        return
    import chromadb

    from eai.settings import DeploymentSettings

    deployment = DeploymentSettings()
    client = chromadb.HttpClient(host=deployment.chroma_host, port=deployment.chroma_port)
    client.get_collection(collection_name)


def build_context(config=None) -> ServerContext:
    start = time.perf_counter()
    from eai.embeddings.base import get_embedding_provider_from_config
    from eai.llm.base import get_llm_provider_from_config
    from eai.rag import query as rag_query
    from eai.settings import AppConfig
    from eai.vector_db.adapters.chroma import DEFAULT_COLLECTION
    from eai.vector_db.base import get_adapter

    log.info("setup imports: %.2f s", time.perf_counter() - start)

    if config is None:
        config = AppConfig.load()
    override = collection_override()
    if override and config.vector_db != "chroma":
        raise ValueError(f"{COLLECTION_ENV} is supported for the chroma backend only")
    collection_name = override or DEFAULT_COLLECTION
    _timed("collection_check", lambda: _check_collection(config, collection_name))
    embedder = _timed("embedder", lambda: get_embedding_provider_from_config(config))
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    if override:
        adapter.collection_name = override  # read by connect()
    _timed("adapter_connect", adapter.connect)
    llm = _timed("llm_provider", lambda: get_llm_provider_from_config(config))
    return ServerContext(config=config, adapter=adapter, llm=llm, pipeline=rag_query)


class ServerStarting(RuntimeError):
    """A call arrived before the set-up has finished: waiting is switched off
    (--setup-wait 0) or the wait ran out. The call did not run; retrying later is valid."""


class PendingContext:
    """The server context while build_context() runs in a background thread (Story 2.4.4).

    The tools and resources can be registered, and the transport can answer server/discover,
    before the set-up has finished. Only reading config, adapter, llm or pipeline needs the
    finished set-up. Once it is done a read returns the value, and if it failed a read raises
    the set-up error. While it is still running, a read waits up to wait_seconds and then raises
    ServerStarting; with wait_seconds 0 it does not wait and raises it at once.
    """

    def __init__(self, builder, wait_seconds: float, on_ready=None):
        self._wait_seconds = wait_seconds
        self._builder = builder
        self._on_ready = on_ready
        self._done = threading.Event()
        self._context = None
        self._error = None
        self._thread = threading.Thread(target=self._run, name="eai-mcp-setup", daemon=True)
        self._thread.start()

    def _run(self):
        try:
            self._context = self._builder()
        except Exception as exc:
            self._error = exc
            log.error("cannot start: %s: %s", type(exc).__name__, exc)
        else:
            self._notify_ready()
        finally:
            self._done.set()

    def _notify_ready(self):
        if self._on_ready is None:
            return
        try:
            self._on_ready()
        except OSError as exc:  # the server still works; only the readiness signal is lost
            log.error("cannot report ready: %s: %s", type(exc).__name__, exc)

    def _ready(self):
        if not self._done.is_set():
            if self._wait_seconds <= 0:
                raise ServerStarting("the server is still starting; retry later")
            if not self._done.wait(self._wait_seconds):
                raise ServerStarting(
                    f"the server set-up has not finished after {self._wait_seconds:g} s; "
                    "retry later"
                )
        if self._error is not None:
            raise self._error
        return self._context

    @property
    def config(self):
        return self._ready().config

    @property
    def adapter(self):
        return self._ready().adapter

    @property
    def llm(self):
        return self._ready().llm

    @property
    def pipeline(self):
        return self._ready().pipeline
