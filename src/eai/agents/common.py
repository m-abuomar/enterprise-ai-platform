"""What both agents share: the model client, the retrieval, the output limit and the error."""

from collections.abc import Callable

from agent_framework import BaseChatClient

from eai.agents.cloudflare_tool_calls import add_missing_content, fix_tool_arguments
from eai.chunking.base import Chunk
from eai.llm.providers.cloudflare import API_BASE, MAX_TOKENS
from eai.rag.query import retrieve_chunks
from eai.settings import AppConfig, DeploymentSettings
from eai.vector_db.base import VectorDBAdapter

Retrieve = Callable[[str], list[Chunk]]
CUT_OFF = "The model's answer was cut off at the output limit."


class AgentError(RuntimeError):
    """The agent run produced no answer that can be trusted."""


def output_limit(config: AppConfig) -> int | None:
    """The most tokens one reply may have; None leaves the provider's default."""
    return MAX_TOKENS if config.llm.provider == "cloudflare" else None


def model_options(temperature: float, max_tokens: int | None) -> dict:
    """The options of every agent; max_tokens is only sent when there is a limit."""
    options = {"temperature": temperature}
    if max_tokens:
        options["max_tokens"] = max_tokens
    return options


def build_retrieve(adapter: VectorDBAdapter, config: AppConfig) -> Retrieve:
    """The project's retrieval with the settings of config.yml."""

    def retrieve(query: str) -> list[Chunk]:
        return retrieve_chunks(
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
    llm = config.llm
    model = config.agent.model_name or llm.model_name
    if llm.provider == "ollama":
        from agent_framework.ollama import OllamaChatClient
        from ollama import AsyncClient

        host = DeploymentSettings().ollama_host
        return OllamaChatClient(model=model, client=AsyncClient(host, timeout=llm.timeout))
    if llm.provider == "cloudflare":
        from agent_framework.openai import OpenAIChatCompletionClient
        from openai import AsyncOpenAI

        settings = DeploymentSettings()
        account_id = settings.cloudflare_account_id
        api_token = settings.cloudflare_api_token
        if not account_id or not api_token:
            raise AgentError("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.")
        return OpenAIChatCompletionClient(
            model=model,
            async_client=AsyncOpenAI(
                api_key=api_token,
                base_url=f"{API_BASE}/accounts/{account_id}/ai/v1",
                timeout=llm.timeout,
            ),
            message_preparer=add_missing_content,
            response_parser=fix_tool_arguments,
        )
    raise AgentError(f"The agent does not support the LLM provider {llm.provider!r}.")
