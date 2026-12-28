"""Planner and retriever on a Microsoft Agent Framework graph (Story 3.2.3).

The planner turns the question into 1 to 3 search queries with one model call; the retriever
runs the project's retrieval for each of them, without a model. The design is in
notes/multi-agent-overview.md. A run that cannot give a plan and passages raises AgentError.
"""

from dataclasses import dataclass

from agent_framework import (
    Agent,
    BaseChatClient,
    Executor,
    WorkflowBuilder,
    WorkflowContext,
    handler,
)
from pydantic import BaseModel, Field, ValidationError

from eai.agents.search_agent import AgentError, Retrieve
from eai.chunking.base import Chunk
from eai.text import one_line

MAX_QUERIES = 3
_MAX_SUPERSTEPS = 2  # one each for the planner and the retriever
PLANNER_INSTRUCTIONS = (
    f"Write 1 to {MAX_QUERIES} short search queries that find the information needed to "
    "answer the question. Do not answer the question yourself."
)


class Plan(BaseModel):
    """The planner's reply; also sent to the model as its response format."""

    queries: list[str] = Field(min_length=1, max_length=MAX_QUERIES)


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


def parse_plan(text: str) -> tuple[str, ...]:
    """Returns the queries of the planner's reply, or raises AgentError."""
    invalid = f"The planner returned an invalid plan: {one_line(text)[:200]!r}"
    try:
        queries = Plan.model_validate_json(text).queries
    except ValidationError as error:
        raise AgentError(invalid) from error
    if not all(query.strip() for query in queries):
        raise AgentError(invalid)
    return tuple(query.strip() for query in queries)


class Planner(Executor):
    def __init__(self, client: BaseChatClient, temperature: float):
        super().__init__(id="planner")
        self._agent = Agent(
            client,
            PLANNER_INSTRUCTIONS,
            default_options={"temperature": temperature, "response_format": Plan},
        )

    @handler
    async def plan(self, question: str, ctx: WorkflowContext[PlannedSearch]) -> None:
        try:
            response = await self._agent.run(question)
        except Exception as error:
            # A timeout has a type but often no message.
            cause = error.__cause__ or error
            detail = f": {one_line(cause)}" if str(cause) else ""
            message = f"The model request failed ({type(cause).__name__}){detail}"
            raise AgentError(message) from error
        await ctx.send_message(PlannedSearch(question, parse_plan(response.text)))


class Retriever(Executor):
    def __init__(self, retrieve: Retrieve):
        super().__init__(id="retriever")
        self._retrieve = retrieve

    @handler
    async def search(self, plan: PlannedSearch, ctx: WorkflowContext[None, Research]) -> None:
        steps = []
        for query in plan.queries:
            try:
                chunks = self._retrieve(query)
            except Exception as error:
                raise AgentError(f"A search failed: {one_line(error)}") from error
            steps.append(StepResult(query, tuple(chunks)))
        if not any(step.passages for step in steps):
            raise AgentError(
                "The search returned nothing: the index is empty or the doc_type filter "
                "matched no chunks."
            )
        await ctx.yield_output(Research(plan.question, tuple(steps)))


async def plan_and_retrieve(
    question: str,
    client: BaseChatClient,
    retrieve: Retrieve,
    temperature: float = 0,
) -> Research:
    """Returns the plan and the passages of each step, or raises AgentError."""
    planner = Planner(client, temperature)
    retriever = Retriever(retrieve)
    # A new workflow for each question, so nothing is carried over.
    workflow = (
        WorkflowBuilder(
            start_executor=planner, max_iterations=_MAX_SUPERSTEPS, output_from=[retriever]
        )
        .add_edge(planner, retriever)
        .build()
    )
    try:
        result = await workflow.run(question)
    except AgentError:
        raise
    except Exception as error:
        raise AgentError(f"The workflow failed: {one_line(error)}") from error
    outputs = result.get_outputs()
    if not outputs:
        raise AgentError("The workflow produced no result.")
    return outputs[0]
