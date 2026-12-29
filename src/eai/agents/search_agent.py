"""A minimal agent (Story 3.1.3): one Microsoft Agent Framework agent with one search tool.

The model decides what to search for; the search is the project's retrieval, with the mode,
top_k and reranker taken from config.yml. The provider comes from
config.llm; the model is agent.model_name, or llm.model_name when unset.

The framework raises neither for a failed tool call nor for a reached step limit, so
ask_agent() checks both and raises AgentError.
"""

from collections.abc import Callable

from agent_framework import Agent, AgentResponse, BaseChatClient, tool
from agent_framework.exceptions import ChatClientException

from eai.agents.cloudflare_tool_calls import add_missing_content, fix_tool_arguments
from eai.chunking.base import Chunk
from eai.llm.base import format_context
from eai.llm.providers.cloudflare import API_BASE, MAX_TOKENS
from eai.rag.query import retrieve_chunks
from eai.settings import AppConfig, DeploymentSettings
from eai.text import answer_problem, one_line
from eai.vector_db.base import VectorDBAdapter

INSTRUCTIONS = (
    "Call the search_docs tool once to find information about the question. "
    "Then answer using only what it returned, and name the source file. "
    "If it does not contain the answer, say so."
)
TOOL_DESCRIPTION = "Search the project's documents and return the most relevant passages."

Search = Callable[[str], str]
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


def build_search(adapter: VectorDBAdapter, config: AppConfig) -> Search:
    retrieve = build_retrieve(adapter, config)

    def search(query: str) -> str:
        chunks = retrieve(query)
        return format_context([(c.source_id, c.text) for c in chunks], config.llm.prompt)

    return search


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


def _check_run(response: AgentResponse, results: list[str], max_tool_rounds: int) -> None:
    """Raises AgentError when the run's answer cannot be trusted."""
    messages = response.messages
    failed = [
        c.exception
        for m in messages
        for c in m.contents
        if c.type == "function_result" and c.exception
    ]
    if failed:
        detail = one_line(failed[0])
        raise AgentError(f"A tool call failed: {detail}")
    rounds = sum(any(c.type == "function_call" for c in m.contents) for m in messages)
    if rounds >= max_tool_rounds:
        raise AgentError(f"The agent reached the limit of {max_tool_rounds} tool rounds.")
    if not rounds:
        raise AgentError("The agent answered without searching.")
    if not any(results):
        raise AgentError(
            "The search returned nothing: the index is empty or the doc_type filter "
            "matched no chunks."
        )
    if not response.text.strip():
        raise AgentError("The agent returned an empty answer.")
    if response.finish_reason == "length":
        raise AgentError(CUT_OFF)
    if problem := answer_problem(response.text):
        raise AgentError(problem)


async def ask_agent(
    question: str,
    client: BaseChatClient,
    search: Search,
    temperature: float = 0,
    *,
    max_tool_rounds: int,
    max_tokens: int | None = None,
):
    """Returns the agent's answer, or raises AgentError."""

    results: list[str] = []

    @tool(description=TOOL_DESCRIPTION, approval_mode="never_require")
    def search_docs(query: str) -> str:
        result = search(query)
        results.append(result)
        return result

    client.function_invocation_configuration["max_iterations"] = max_tool_rounds
    agent = Agent(
        client,
        INSTRUCTIONS,
        tools=[search_docs],
        default_options=model_options(temperature, max_tokens),
    )
    try:
        response = await agent.run(question)
    except ChatClientException as error:
        # The framework wraps the client's error; a timeout has a type but often no message.
        cause = error.__cause__ or error
        detail = f": {cause}" if str(cause) else ""
        raise AgentError(f"The model request failed ({type(cause).__name__}){detail}") from error

    _check_run(response, results, max_tool_rounds)
    return response.text
