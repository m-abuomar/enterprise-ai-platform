"""The agent with a fake model and a fake search: no network, no vector database."""

import asyncio

import pytest
from agent_framework import (
    BaseChatClient,
    ChatResponse,
    Content,
    FunctionInvocationLayer,
    Message,
)

from eai.agents.search_agent import AgentError, ask_agent, build_client
from eai.settings import AgentConfig, AppConfig


class FakeClient(FunctionInvocationLayer, BaseChatClient):
    """Calls search_docs for the first `tool_turns` turns, then answers with the last result."""

    def __init__(self, tool_turns: int, **kwargs):
        super().__init__(**kwargs)
        self.tool_turns = tool_turns
        self.calls = 0

    async def _inner_get_response(self, *, messages, stream, options, **kwargs):
        self.calls += 1
        results = [c.result for m in messages for c in m.contents if c.type == "function_result"]
        if self.calls <= self.tool_turns and str(options.get("tool_choice")) != "none":
            content = Content.from_function_call(
                call_id=f"call-{self.calls}", name="search_docs", arguments={"query": "q"}
            )
        else:
            content = Content.from_text(f"answer from: {results[-1] if results else None}")
        return ChatResponse(messages=[Message(role="assistant", contents=[content])])


def ask(tool_turns: int, search=lambda query: f"passage for {query}", **limits) -> str:
    return asyncio.run(ask_agent("question", FakeClient(tool_turns), search, **limits))


def test_answers_from_the_search_result():
    assert ask(1) == "answer from: passage for q"


def test_failed_search_raises():
    def failing(query):
        raise RuntimeError("search is down")

    with pytest.raises(AgentError, match="tool call failed"):
        ask(1, failing)


def test_step_limit_raises():
    with pytest.raises(AgentError, match="limit"):
        ask(100)


def test_step_limit_is_configurable():
    assert ask(3, max_tool_rounds=4) == "answer from: passage for q"
    with pytest.raises(AgentError, match="limit of 2"):
        ask(2, max_tool_rounds=2)


def test_step_limit_below_two_is_rejected():
    with pytest.raises(ValueError):
        AgentConfig(max_tool_rounds=1)


@pytest.mark.parametrize(
    "agent_model, expected", [(None, "llm-model"), ("agent-model", "agent-model")]
)
def test_model_name(agent_model, expected):
    config = AppConfig()
    config.llm.model_name = "llm-model"
    config.agent.model_name = agent_model

    assert build_client(config).model == expected


def test_answer_without_searching_raises():
    with pytest.raises(AgentError, match="without searching"):
        ask(0)


def test_unknown_provider_raises():
    config = AppConfig()
    config.llm.provider = "other"

    with pytest.raises(AgentError, match="other"):
        build_client(config)


@pytest.mark.parametrize(
    "provider, class_name",
    [("ollama", "OllamaChatClient"), ("cloudflare", "OpenAIChatCompletionClient")],
)
def test_builds_the_client_for_each_provider(monkeypatch, provider, class_name):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    config = AppConfig()
    config.llm.provider = provider

    assert type(build_client(config)).__name__ == class_name
