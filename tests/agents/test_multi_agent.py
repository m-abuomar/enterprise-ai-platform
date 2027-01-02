"""The planner, retriever and executor with a fake model and a fake search."""

import asyncio

import pytest
from agent_framework import BaseChatClient, ChatResponse, Message

from eai.agents import multi_agent
from eai.agents.common import AgentError
from eai.agents.multi_agent import ask_multi_agent
from eai.chunking.chunk import Chunk
from eai.settings import AgentConfig, PromptConfig

PLAN = '{"queries": ["python version", "local development"]}'


class FakeClient(BaseChatClient):
    """Returns the given replies in order, or raises them, and records what it was asked."""

    def __init__(self, *replies: str | Exception, **kwargs):
        super().__init__(**kwargs)
        self.replies = list(replies)
        self.requests = []

    async def _inner_get_response(self, *, messages, stream, options, **kwargs):
        self.requests.append((messages, options))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatResponse(messages=[Message("assistant", [reply])])


def chunk(text: str, source: str = "a.md") -> Chunk:
    return Chunk(id=f"{source}:{text}", text=text, source_id=source, chunk_index=0)


def found(query):
    return [chunk(query)]


def awaitable(retrieve):
    async def run_retrieve(query):
        return retrieve(query)

    return run_retrieve


def ask(client, retrieve=found, max_queries=3) -> str:
    return asyncio.run(
        ask_multi_agent(
            "question", client, awaitable(retrieve), PromptConfig(), max_queries=max_queries
        )
    )


def run(plan=PLAN, retrieve=found, answer="answer"):
    return ask(FakeClient(plan, answer), retrieve)


def executor_prompt(retrieve) -> str:
    client = FakeClient(PLAN, "answer")
    ask(client, retrieve)
    return client.requests[1][0][-1].text


def test_one_question_runs_through_all_three_roles():
    client = FakeClient(PLAN, "  Python 3.13 (a.md).  ")
    searched = []

    def retrieve(query):
        searched.append(query)
        return [chunk(f"about {query}")]

    assert ask(client, retrieve) == "Python 3.13 (a.md)."
    assert searched == ["question", "python version", "local development"]
    assert len(client.requests) == 2


def test_executor_gets_the_passages_their_sources_and_the_question():
    prompt = executor_prompt(lambda query: [chunk(f"about {query}", "guide.md")])

    assert "guide.md" in prompt
    assert "about python version" in prompt
    assert "about local development" in prompt
    assert "Question: question" in prompt


def test_passages_of_the_question_come_first():
    prompt = executor_prompt(lambda query: [chunk(f"about {query}")])

    assert prompt.index("about question") < prompt.index("about python version")


def test_executor_uses_the_configured_template():
    client = FakeClient('{"queries": ["a"]}', "answer")
    prompt = PromptConfig(template="Use {context} for {question}", source_format="{source}={text}")

    asyncio.run(
        ask_multi_agent("why", client, awaitable(lambda q: [chunk("x")]), prompt, max_queries=3)
    )

    [message] = client.requests[1][0]
    assert message.text == "Use a.md=x for why"


def test_executor_gets_each_passage_once():
    prompt = executor_prompt(lambda query: [chunk("shared"), chunk(f"about {query}")])

    assert prompt.count("shared") == 1


def test_same_text_from_two_sources_is_kept():
    prompt = executor_prompt(lambda query: [chunk("same", "a.md"), chunk("same", "b.md")])

    assert "a.md" in prompt
    assert "b.md" in prompt


def test_planner_is_given_the_query_limit():
    client = FakeClient('{"queries": ["a"]}', "answer")

    ask(client, max_queries=3)

    messages, options = client.requests[0]
    assert messages[-1].text == "question"
    assert options["response_format"].model_json_schema()["properties"]["queries"]["maxItems"] == 2


def test_more_queries_than_the_limit_raises():
    with pytest.raises(AgentError, match="invalid plan"):
        ask(FakeClient(PLAN), max_queries=2)


def test_a_limit_of_1_searches_only_the_question_without_a_plan():
    client = FakeClient("answer")
    searched = []

    def retrieve(query):
        searched.append(query)
        return [chunk("x")]

    assert ask(client, retrieve, max_queries=1) == "answer"
    assert searched == ["question"]
    assert len(client.requests) == 1


@pytest.mark.parametrize("value", [0, 4])
def test_query_limit_outside_1_to_3_is_rejected(value):
    with pytest.raises(ValueError):
        AgentConfig(max_queries=value)


class CutOffClient(FakeClient):
    """The reply at position `cut` stops at the output limit."""

    def __init__(self, cut: int, *replies: str):
        super().__init__(*replies)
        self.cut = cut

    async def _inner_get_response(self, **kwargs):
        response = await super()._inner_get_response(**kwargs)
        if len(self.requests) == self.cut:
            response.finish_reason = "length"
        return response


@pytest.mark.parametrize("cut", [1, 2], ids=["planner", "executor"])
def test_a_cut_off_reply_raises(cut):
    with pytest.raises(AgentError, match="cut off"):
        ask(CutOffClient(cut, PLAN, "Half an"))


@pytest.mark.parametrize("max_tokens", [None, 512])
def test_the_output_limit_reaches_every_model_call(max_tokens):
    client = FakeClient(PLAN, "answer")

    asyncio.run(
        ask_multi_agent(
            "q", client, awaitable(found), PromptConfig(), max_queries=3, max_tokens=max_tokens
        )
    )

    assert [options.get("max_tokens") for _, options in client.requests] == [max_tokens] * 2


@pytest.mark.parametrize("answer", ["", "  \n "])
def test_empty_answer_raises(answer):
    with pytest.raises(AgentError, match="empty answer"):
        run(answer=answer)


@pytest.mark.parametrize(
    "answer",
    [
        "dev-environment.md",
        "[Source: dev-environment.md]",
        "(Source: a.md)",
        "Sources: a.md, notes/b.txt and c.PDF.",
    ],
)
def test_answer_that_only_names_sources_raises(answer):
    with pytest.raises(AgentError, match="only names its sources"):
        run(answer=answer)


@pytest.mark.parametrize(
    "answer",
    ["Python 3.13 (a.md).", "No. [a.md]", "3.13", "host.docker.internal", "The source file"],
)
def test_short_answer_with_content_is_accepted(answer):
    assert run(answer=answer) == answer


@pytest.mark.parametrize(
    "replies", [(TimeoutError(),), (PLAN, TimeoutError())], ids=["planner", "executor"]
)
def test_failed_model_request_raises(replies):
    with pytest.raises(AgentError, match=r"model request failed \(TimeoutError\)$"):
        ask(FakeClient(*replies))


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "Search for Python.",
        f"```json\n{PLAN}\n```",
        '{"queries": []}',
        '{"queries": ["a", "b", "c"]}',
        '{"queries": ["a", "  "]}',
    ],
)
def test_invalid_plan_raises_without_searching(reply):
    searched = []

    with pytest.raises(AgentError, match="invalid plan"):
        run(reply, searched.append)

    assert searched == []


def test_failed_search_raises_on_one_line():
    def failing(query):
        raise ConnectionError("database\n  is down")

    with pytest.raises(AgentError, match="A search failed: database is down$"):
        run(retrieve=failing)


def test_no_passages_at_all_raises():
    with pytest.raises(AgentError, match="search returned nothing"):
        run(retrieve=lambda query: [])


def test_one_step_without_passages_is_accepted():
    retrieve = lambda query: [chunk(query)] if query == "python version" else []  # noqa: E731

    assert run(retrieve=retrieve) == "answer"


def test_an_unexpected_failure_in_the_graph_is_one_line(monkeypatch):
    def broken(*args):
        raise RuntimeError("bad\n  template")

    monkeypatch.setattr(multi_agent, "build_grounded_prompt", broken)

    with pytest.raises(AgentError, match="^The workflow failed: bad template$"):
        run()


def test_a_graph_without_output_raises(monkeypatch):
    class NoOutput:
        """Stands in for the builder and the workflow it builds."""

        def __init__(self, **kwargs):
            pass

        def add_edge(self, *args):
            return self

        def build(self):
            return self

        async def run(self, question):
            return self

        def get_outputs(self):
            return []

    monkeypatch.setattr(multi_agent, "WorkflowBuilder", NoOutput)

    with pytest.raises(AgentError, match="produced no answer"):
        run()
