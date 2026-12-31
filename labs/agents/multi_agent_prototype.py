"""Planner, retriever and executor on a WorkflowBuilder graph (3.2.2).

Piped into a one-off container, one mode per process so each has its own peak:
    docker compose run --rm -T app python - fake   < labs/agents/multi_agent_prototype.py
    docker compose run --rm -T app python - multi  < labs/agents/multi_agent_prototype.py
    docker compose run --rm -T app python - single < labs/agents/multi_agent_prototype.py
fake needs no model and no index. multi and single use the provider in the config
(override with EAI_LLM_PROVIDER and EAI_LLM_MODEL_NAME).
"""

import asyncio
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from agent_framework import (
    Agent,
    BaseChatClient,
    ChatMiddleware,
    ChatMiddlewareLayer,
    ChatResponse,
    Executor,
    FunctionInvocationLayer,
    Message,
    WorkflowBuilder,
    WorkflowContext,
    handler,
)
from pydantic import BaseModel, Field, ValidationError

from eai.agents.common import AgentError, build_client
from eai.agents.search_agent import ask_agent, build_search
from eai.embeddings.base import get_embedding_provider_from_config
from eai.llm.prompt import format_context
from eai.rag.query import retrieve_chunks
from eai.settings import AppConfig
from eai.text import one_line
from eai.vector_db.base import get_adapter

QUESTIONS = (  # from eval/golden_set.yaml, so the right answers are known
    "Git commands leave files owned by root",
    "Should I create a venv inside the Dev Container?",
    "What is the difference between supervised and unsupervised learning?",
)
MAX_QUERIES = 3
MAX_STEPS = 3  # one superstep each for the planner, the retriever and the executor
PLANNER_INSTRUCTIONS = (
    f"Write 1 to {MAX_QUERIES} short search queries that find the information needed to "
    "answer the question. Do not answer the question yourself."
)
EXECUTOR_INSTRUCTIONS = (
    "Answer the question using only the passages, and name the source file. "
    "If the passages do not contain the answer, say so."
)


class CallLog(ChatMiddleware):
    """Records the input tokens of each model call (None when the client reports none)."""

    def __init__(self):
        self.calls: list[int | None] = []

    async def process(self, context, call_next):
        self.calls.append(None)
        await call_next()
        usage = context.result.usage_details or {}
        self.calls[-1] = usage.get("input_token_count")


class Plan(BaseModel):
    """The planner's reply; also sent to the model as its response format."""

    queries: list[str] = Field(min_length=1, max_length=MAX_QUERIES)


def parse_plan(text: str) -> list[str]:
    invalid = f"The planner returned an invalid plan: {one_line(text)[:200]!r}"
    try:
        queries = Plan.model_validate_json(text).queries
    except ValidationError as error:
        raise AgentError(invalid) from error
    if not all(query.strip() for query in queries):
        raise AgentError(invalid)
    return queries


async def run_model(client, log, instructions, prompt, temperature, response_format) -> str:
    options = {"temperature": temperature}
    if response_format:
        options["response_format"] = response_format
    agent = Agent(client, instructions, default_options=options, middleware=[log])
    return (await agent.run(prompt)).text.strip()


class Planner(Executor):
    def __init__(self, ask_model):
        super().__init__(id="planner")
        self.ask_model = ask_model

    @handler
    async def plan(self, question: str, ctx: WorkflowContext[list]) -> None:
        ctx.set_state("question", question)
        text = await self.ask_model(PLANNER_INSTRUCTIONS, question, Plan)
        print(f"  plan: {one_line(text)[:200]}")
        await ctx.send_message(parse_plan(text))


class Retriever(Executor):
    def __init__(self, retrieve):
        super().__init__(id="retriever")
        self.retrieve = retrieve

    @handler
    async def search(self, queries: list, ctx: WorkflowContext[str]) -> None:
        found = {}
        for query in queries:
            try:
                chunks = self.retrieve(query)
            except Exception as error:
                raise AgentError(f"A search failed: {one_line(error)}") from error
            for chunk in chunks:
                found.setdefault((chunk.source_id, chunk.text), chunk)
        if not found:
            raise AgentError("The search returned nothing.")
        print(f"  passages: {len(found)} from {len(queries)} queries")
        prompt_config = AppConfig.load().llm.prompt
        await ctx.send_message(format_context(list(found), prompt_config))


class Answerer(Executor):
    def __init__(self, ask_model):
        super().__init__(id="executor")
        self.ask_model = ask_model

    @handler
    async def answer(self, passages: str, ctx: WorkflowContext[None, str]) -> None:
        prompt = f"Passages:\n{passages}\n\nQuestion: {ctx.get_state('question')}"
        text = await self.ask_model(EXECUTOR_INSTRUCTIONS, prompt)
        if not text:
            raise AgentError("The executor returned an empty answer.")
        await ctx.yield_output(text)


async def ask_multi(question, client, log, retrieve, temperature=0, max_steps=MAX_STEPS) -> str:
    async def ask_model(instructions, prompt, response_format=None):
        try:
            return await run_model(client, log, instructions, prompt, temperature, response_format)
        except Exception as error:
            raise AgentError(f"The model request failed: {one_line(error)}") from error

    planner = Planner(ask_model)
    retriever = Retriever(retrieve)
    answerer = Answerer(ask_model)
    # A new workflow for each question, so no state is carried over.
    workflow = (
        WorkflowBuilder(start_executor=planner, max_iterations=max_steps, output_from=[answerer])
        .add_edge(planner, retriever)
        .add_edge(retriever, answerer)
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
        raise AgentError("The workflow produced no answer.")
    return outputs[0]


class FakeClient(FunctionInvocationLayer, ChatMiddlewareLayer, BaseChatClient):
    """Returns the given replies in order, without a model."""

    def __init__(self, *replies: str, **kwargs):
        super().__init__(**kwargs)
        self.replies = list(replies)

    def _inner_get_response(self, *, messages, stream, options, **kwargs):
        async def reply():
            return ChatResponse(messages=[Message("assistant", [self.replies.pop(0)])])

        return reply()


def fake_cases() -> None:
    def found(query):
        return [SimpleNamespace(source_id="a.md", text="Python 3.13.")]

    def broken(query):
        raise ConnectionError("database is down")

    plan = '{"queries": ["python version", "local development"]}'
    answer = "Python 3.13 (a.md)."
    cases = {
        "valid plan": ((plan, answer), found, MAX_STEPS),
        "plan is not JSON": (("Search for Python.",), found, MAX_STEPS),
        "plan has 4 queries": (('{"queries": ["a", "b", "c", "d"]}',), found, MAX_STEPS),
        "failed search": ((plan,), broken, MAX_STEPS),
        "empty results": ((plan,), lambda query: [], MAX_STEPS),
        "empty answer": ((plan, ""), found, MAX_STEPS),
        "model request fails": ((), found, MAX_STEPS),
        "step limit of 2": ((plan, answer), found, 2),
    }
    for name, (replies, retrieve, max_steps) in cases.items():
        print(f"{name}:")
        log = CallLog()
        try:
            outcome = asyncio.run(
                ask_multi(QUESTIONS[0], FakeClient(*replies), log, retrieve, max_steps=max_steps)
            )
        except AgentError as error:
            outcome = f"AgentError: {error}"
        print(f"  {outcome}\n  model calls: {len(log.calls)}", flush=True)


def peak(path: str) -> str:
    try:
        return f"{int(Path(path).read_text()) / 1024**2:.0f} MiB"
    except (OSError, ValueError):
        return "not read"


def real_runs(mode: str) -> None:
    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    adapter.connect()

    def retrieve(query):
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

    model = config.agent.model_name or config.llm.model_name
    print(f"mode={mode} provider={config.llm.provider} model={model}")
    for question in QUESTIONS:
        print(f"question: {question}", flush=True)
        log = CallLog()
        client = build_client(config)
        start = time.perf_counter()
        try:
            if mode == "multi":
                run = ask_multi(question, client, log, retrieve, config.llm.temperature)
            else:
                client.chat_middleware = [log]
                run = ask_agent(
                    question,
                    client,
                    build_search(adapter, config),
                    config.llm.temperature,
                    max_tool_rounds=config.agent.max_tool_rounds,
                )
            outcome = asyncio.run(run)
        except AgentError as error:
            outcome = f"AgentError: {error}"
        seconds = time.perf_counter() - start
        print(f"  answer: {outcome}")
        print(f"  {seconds:.1f} s, model calls: {len(log.calls)}, input tokens: {log.calls}")
    print(f"container memory peak: {peak('/sys/fs/cgroup/memory.peak')}")
    print(f"container swap peak: {peak('/sys/fs/cgroup/memory.swap.peak')}")


if __name__ == "__main__":
    modes = ("fake", "multi", "single")
    if len(sys.argv) != 2 or sys.argv[1] not in modes:
        sys.exit("Usage: python - fake|multi|single < labs/agents/multi_agent_prototype.py")
    if sys.argv[1] == "fake":
        fake_cases()
    else:
        real_runs(sys.argv[1])
