"""A minimal agent (Story 3.1.3): one Microsoft Agent Framework agent with one search tool.

The model decides what to search for; the search is the project's retrieval, with the mode,
top_k and reranker taken from config.yml. The provider comes from
config.llm; the model is agent.model_name, or llm.model_name when unset.

The framework raises neither for a failed tool call nor for a reached step limit, so
ask_agent() checks both and raises AgentError.
"""

from collections.abc import Awaitable, Callable

from agent_framework import Agent, AgentResponse, BaseChatClient, tool
from agent_framework.exceptions import ChatClientException

from eai.agents.common import CUT_OFF, AgentError, Retrieve, build_retrieve, model_options
from eai.llm.answer_check import answer_problem
from eai.llm.prompt import format_context
from eai.settings import AppConfig
from eai.text import one_line
from eai.vector_db.base import VectorDBAdapter

INSTRUCTIONS = (
    "Call the search_docs tool once to find information about the question. "
    "Then answer using only what it returned, and name the source file. "
    "If it does not contain the answer, say so."
)
TOOL_DESCRIPTION = "Search the project's documents and return the most relevant passages."

Search = Callable[[str], Awaitable[str]]


def build_search(
    adapter: VectorDBAdapter, config: AppConfig, retrieve: Retrieve | None = None
) -> Search:
    """The search tool's function; rag_eval passes a retrieve that records the passages."""
    retrieve = retrieve or build_retrieve(adapter, config)

    async def search(query: str) -> str:
        chunks = await retrieve(query)
        return format_context([(c.source_id, c.text) for c in chunks], config.llm.prompt)

    return search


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
    async def search_docs(query: str) -> str:
        result = await search(query)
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
        detail = f": {one_line(cause)}" if str(cause) else ""
        raise AgentError(f"The model request failed ({type(cause).__name__}){detail}") from error

    _check_run(response, results, max_tool_rounds)
    return response.text
