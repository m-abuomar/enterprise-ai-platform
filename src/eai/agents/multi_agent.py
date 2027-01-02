"""Planner, retriever and executor on a Microsoft Agent Framework graph (Story 3.2).

The planner adds search queries to the question with one model call; the retriever runs the
project's retrieval for the question and each of them, without a model; the executor answers from
those passages with a second model call. The design is in notes/multi-agent-overview.md. A run that
cannot give an answer raises AgentError.
"""

from dataclasses import dataclass

from agent_framework import (
    Agent,
    AgentResponse,
    BaseChatClient,
    Executor,
    WorkflowBuilder,
    WorkflowContext,
    handler,
)
from pydantic import BaseModel, Field, ValidationError, create_model

from eai.agents.common import CUT_OFF, AgentError, Retrieve, model_options
from eai.chunking.chunk import Chunk
from eai.llm.answer_check import answer_problem
from eai.llm.prompt import build_grounded_prompt
from eai.settings import PromptConfig
from eai.text import one_line

_MAX_SUPERSTEPS = 3  # one each for the planner, the retriever and the executor


def planner_instructions(max_queries: int) -> str:
    wanted = (
        f"1 to {max_queries} short search queries that find"
        if max_queries > 1
        else "1 short search query that finds"
    )
    return (
        f"Write {wanted} the information needed to answer the question. "
        "Do not answer the question yourself."
    )


def plan_format(max_queries: int) -> type[BaseModel]:
    """The planner's reply; also sent to the model as its response format."""
    return create_model("Plan", queries=(list[str], Field(min_length=1, max_length=max_queries)))


@dataclass(frozen=True)
class PlannedSearch:
    """What the planner sends to the retriever."""

    question: str
    queries: tuple[str, ...]


@dataclass(frozen=True)
class StepResult:
    """One query of the plan and what its search returned, best first."""

    query: str
    passages: tuple[Chunk, ...]


@dataclass(frozen=True)
class Research:
    """The plan of a question and the passages found for each of its steps."""

    question: str
    steps: tuple[StepResult, ...]

    @property
    def passages(self) -> tuple[Chunk, ...]:
        """The passages of all steps in step order, without duplicates."""
        unique: dict[tuple[str, str], Chunk] = {}
        for step in self.steps:
            for chunk in step.passages:
                unique.setdefault((chunk.source_id, chunk.text), chunk)
        return tuple(unique.values())


def parse_plan(text: str, plan_model: type[BaseModel]) -> tuple[str, ...]:
    """Returns the queries of the planner's reply, or raises AgentError."""
    invalid = f"The planner returned an invalid plan: {one_line(text)[:200]!r}"
    try:
        queries = plan_model.model_validate_json(text).queries
    except ValidationError as error:
        raise AgentError(invalid) from error
    if not all(query.strip() for query in queries):
        raise AgentError(invalid)
    return tuple(query.strip() for query in queries)


async def _run_model(agent: Agent, prompt: str) -> AgentResponse:
    """One model call; a failed request becomes an AgentError on one line."""
    try:
        response = await agent.run(prompt)
    except Exception as error:
        # A timeout has a type but often no message.
        cause = error.__cause__ or error
        detail = f": {one_line(cause)}" if str(cause) else ""
        raise AgentError(f"The model request failed ({type(cause).__name__}){detail}") from error
    if response.finish_reason == "length":
        raise AgentError(CUT_OFF)
    return response


class Planner(Executor):
    """Sends the question as the first search, followed by the queries the model adds.

    max_queries counts the question; at 1 the model is not called.
    """

    def __init__(
        self,
        client: BaseChatClient,
        temperature: float,
        max_queries: int,
        max_tokens: int | None = None,
    ):
        super().__init__(id="planner")
        self._agent = None
        planned = max_queries - 1
        if planned:
            self._plan_format = plan_format(planned)
            self._agent = Agent(
                client,
                planner_instructions(planned),
                default_options={
                    **model_options(temperature, max_tokens),
                    "response_format": self._plan_format,
                },
            )

    @handler
    async def plan(self, question: str, ctx: WorkflowContext[PlannedSearch]) -> None:
        queries: tuple[str, ...] = ()
        if self._agent:
            response = await _run_model(self._agent, question)
            queries = parse_plan(response.text, self._plan_format)
        # First, so its passages lead the prompt: planned queries can lose the question's context.
        await ctx.send_message(PlannedSearch(question, (question, *queries)))


class Retriever(Executor):
    def __init__(self, retrieve: Retrieve):
        super().__init__(id="retriever")
        self._retrieve = retrieve

    @handler
    async def search(self, plan: PlannedSearch, ctx: WorkflowContext[Research]) -> None:
        steps = []
        for query in plan.queries:
            try:
                chunks = await self._retrieve(query)
            except Exception as error:
                raise AgentError(f"A search failed: {one_line(error)}") from error
            steps.append(StepResult(query, tuple(chunks)))
        if not any(step.passages for step in steps):
            raise AgentError(
                "The search returned nothing: the index is empty or the doc_type filter "
                "matched no chunks."
            )
        await ctx.send_message(Research(plan.question, tuple(steps)))


class Answerer(Executor):
    """The executor role: answers from the retrieved passages with the llm.prompt template."""

    def __init__(
        self,
        client: BaseChatClient,
        temperature: float,
        prompt: PromptConfig,
        max_tokens: int | None = None,
    ):
        super().__init__(id="executor")
        self._prompt = prompt
        # No instructions: the template carries them, as for the plain query and the MCP ask.
        self._agent = Agent(client, default_options=model_options(temperature, max_tokens))

    @handler
    async def answer(self, research: Research, ctx: WorkflowContext[None, str]) -> None:
        passages = research.passages
        prompt = build_grounded_prompt(
            research.question,
            [c.text for c in passages],
            [{"source": c.source_id} for c in passages],
            self._prompt,
        )
        response = await _run_model(self._agent, prompt)
        text = response.text.strip()
        if not text:
            raise AgentError("The executor returned an empty answer.")
        if problem := answer_problem(text):
            raise AgentError(problem)
        await ctx.yield_output(text)


def build_workflow(
    client: BaseChatClient,
    retrieve: Retrieve,
    prompt: PromptConfig,
    temperature: float = 0,
    *,
    max_queries: int,
    max_tokens: int | None = None,
):
    """The graph of the three roles; building it calls neither the model nor the search."""
    planner = Planner(client, temperature, max_queries, max_tokens)
    retriever = Retriever(retrieve)
    answerer = Answerer(client, temperature, prompt, max_tokens)
    return (
        WorkflowBuilder(
            start_executor=planner, max_iterations=_MAX_SUPERSTEPS, output_from=[answerer]
        )
        .add_edge(planner, retriever)
        .add_edge(retriever, answerer)
        .build()
    )


async def ask_multi_agent(
    question: str,
    client: BaseChatClient,
    retrieve: Retrieve,
    prompt: PromptConfig,
    temperature: float = 0,
    *,
    max_queries: int,
    max_tokens: int | None = None,
) -> str:
    """Returns the answer of the three roles, or raises AgentError."""
    # A new workflow for each question, so nothing is carried over.
    workflow = build_workflow(
        client,
        retrieve,
        prompt,
        temperature,
        max_queries=max_queries,
        max_tokens=max_tokens,
    )
    try:
        result = await workflow.run(question)
    except AgentError:
        raise
    except Exception as error:
        raise AgentError(f"The workflow failed: {one_line(error)}") from error
    outputs = result.get_outputs()
    if not outputs:
        raise AgentError("The workflow produced no answer.")
    return outputs[0]
