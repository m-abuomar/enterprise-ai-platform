"""Server setup for the MCP server (Story 2.2.3).

build_context() builds config, embedder, adapter and LLM provider once, in the order
eai.scripts.rag_query uses. The heavy imports live inside it, so importing this module
(and pytest collection) loads nothing heavy and builds nothing. Start-up took 36 to 37 s
in the 2.2.2 Lab, mostly imports and the embedder, so it must not run per call.

stdio carries the protocol on stdout: log to stderr only (configured in server.main).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

log = logging.getLogger("eai.mcp_server")


@dataclass
class ServerContext:
    config: Any
    adapter: Any
    llm: Any


def _timed(name, fn):
    start = time.perf_counter()
    value = fn()
    log.info("setup %s: %.2f s", name, time.perf_counter() - start)
    return value


def _check_production_collection(config) -> None:
    """Fail before connect() if the Chroma collection is missing: connect() calls
    get_or_create_collection, which would create an empty one and hide the problem.
    get_collection raises and creates nothing."""
    if config.vector_db != "chroma":
        return
    import chromadb

    from eai.settings import DeploymentSettings
    from eai.vector_db.adapters.chroma import DEFAULT_COLLECTION

    deployment = DeploymentSettings()
    client = chromadb.HttpClient(host=deployment.chroma_host, port=deployment.chroma_port)
    client.get_collection(DEFAULT_COLLECTION)


def build_context(config=None) -> ServerContext:
    start = time.perf_counter()
    import eai.registrations  # noqa: F401 - registers loaders, embedders, adapters, providers
    from eai.embeddings.base import get_embedding_provider_from_config
    from eai.llm.base import get_llm_provider_from_config
    from eai.settings import AppConfig
    from eai.vector_db.base import get_adapter

    log.info("setup imports: %.2f s", time.perf_counter() - start)

    if config is None:
        config = AppConfig.load()
    _timed("collection_check", lambda: _check_production_collection(config))
    embedder = _timed("embedder", lambda: get_embedding_provider_from_config(config))
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    _timed("adapter_connect", adapter.connect)
    llm = _timed("llm_provider", lambda: get_llm_provider_from_config(config))
    return ServerContext(config=config, adapter=adapter, llm=llm)
