"""The planner and retriever with a fake model and a fake search."""

import asyncio

import pytest
from agent_framework import BaseChatClient, ChatResponse, Message

from eai.agents.multi_agent import Plan, plan_and_retrieve
from eai.agents.search_agent import AgentError
from eai.chunking.base import Chunk

PLAN = '{"queries": ["python version", "local development"]}'


class FakeClient(BaseChatClient):
    """Returns the given reply, or raises it, and records what it was asked."""

    def __init__(self, reply: str | Exception, **kwargs):
        super().__init__(**kwargs)
        self.reply = reply
        self.requests = []

    async def _inner_get_response(self, *, messages, stream, options, **kwargs):
        self.requests.append((messages, options))
        if isinstance(self.reply, Exception):
            raise self.reply
        return ChatResponse(messages=[Message("assistant", [self.reply])])


def chunk(text: str, source: str = "a.md") -> Chunk:
    return Chunk(id=f"{source}:{text}", text=text, source_id=source, chunk_index=0)


def run(reply=PLAN, retrieve=lambda query: [chunk(query)]):
    return asyncio.run(plan_and_retrieve("question", FakeClient(reply), retrieve))


def test_returns_the_passages_of_each_step():
    research = run()

    assert research.question == "question"
    assert [(step.query, step.passages) for step in research.steps] == [
        ("python version", (chunk("python version"),)),
        ("local development", (chunk("local development"),)),
    ]


def test_passages_of_all_steps_have_no_duplicates():
    research = run(retrieve=lambda query: [chunk("shared"), chunk(query)])

    assert [c.text for c in research.passages] == [
        "shared",
        "python version",
        "local development",
    ]


def test_same_text_from_two_sources_is_kept():
    research = run(retrieve=lambda query: [chunk("same", "a.md"), chunk("same", "b.md")])

    assert [c.source_id for c in research.passages] == ["a.md", "b.md"]


def test_planner_makes_one_call_with_the_response_format():
    client = FakeClient(PLAN)

    asyncio.run(plan_and_retrieve("question", client, lambda query: [chunk(query)]))

    [(messages, options)] = client.requests
    assert messages[-1].text == "question"
    assert options["response_format"] is Plan


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "Search for Python.",
        f"```json\n{PLAN}\n```",
        '{"queries": []}',
        '{"queries": ["a", "b", "c", "d"]}',
        '{"queries": ["a", "  "]}',
    ],
)
def test_invalid_plan_raises_without_searching(reply):
    searched = []

    with pytest.raises(AgentError, match="invalid plan"):
        run(reply, searched.append)

    assert searched == []


def test_failed_model_request_raises():
    with pytest.raises(AgentError, match=r"model request failed \(TimeoutError\)$"):
        run(TimeoutError())


def test_failed_search_raises_on_one_line():
    def failing(query):
        raise ConnectionError("database\n  is down")

    with pytest.raises(AgentError, match="A search failed: database is down$"):
        run(retrieve=failing)


def test_no_passages_at_all_raises():
    with pytest.raises(AgentError, match="search returned nothing"):
        run(retrieve=lambda query: [])


def test_one_step_without_passages_is_accepted():
    research = run(retrieve=lambda query: [chunk(query)] if query == "python version" else [])

    assert [len(step.passages) for step in research.steps] == [1, 0]
