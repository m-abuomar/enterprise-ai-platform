"""What both agents share: the model client, the retrieval, the output limit and the error."""

import asyncio
from collections.abc import Awaitable, Callable

from agent_framework import BaseChatClient

from eai.agents.clients.base import AGENT_CLIENTS
from eai.chunking.chunk import Chunk
from eai.rag.query import retrieve_chunks
from eai.settings import AppConfig
from eai.vector_db.base import VectorDBAdapter

Retrieve = Callable[[str], Awaitable[list[Chunk]]]
CUT_OFF = (
    "The model's answer was cut off at the output limit (llm.max_tokens sets it for cloudflare)."
)


class AgentError(RuntimeError):
    """The agent run produced no answer that can be trusted."""


def output_limit(config: AppConfig) -> int | None:
    """The most tokens one reply may have; None leaves the provider's default."""
    provider = AGENT_CLIENTS.get(config.llm.provider)
    return provider().output_limit(config) if provider else None


def model_options(temperature: float, max_tokens: int | None) -> dict:
    """The options of every agent; max_tokens is only sent when there is a limit."""
    options = {"temperature": temperature}
    if max_tokens:
        options["max_tokens"] = max_tokens
    return options


def build_retrieve(adapter: VectorDBAdapter, config: AppConfig) -> Retrieve:
    """The project's retrieval with the settings of config.yml, run in a worker thread."""

    async def retrieve(query: str) -> list[Chunk]:
        return await asyncio.to_thread(
            retrieve_chunks,
            adapter,
            query,
            config.retrieval.mode,
            config.retrieval.doc_type,
            config.retrieval.top_k,
            config.reranker.model_name if config.reranker.enabled else None,
            config.hybrid_search.candidate_depth,
            config.hybrid_search.rrf_k,
        )

    return retrieve


def build_client(config: AppConfig) -> BaseChatClient:
    provider = AGENT_CLIENTS.get(config.llm.provider)
    if not provider:
        raise AgentError(f"The agent does not support the LLM provider {config.llm.provider!r}.")
    return provider().build(config, config.agent.model_name or config.llm.model_name)
