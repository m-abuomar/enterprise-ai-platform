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
from agent_framework.exceptions import ChatClientException

from eai.agents import search_agent
from eai.agents.search_agent import AgentError, ask_agent, build_client, build_search
from eai.chunking.base import Chunk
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


def ask(tool_turns: int, search=lambda query: f"passage for {query}", max_tool_rounds=3) -> str:
    client = FakeClient(tool_turns)
    return asyncio.run(ask_agent("question", client, search, max_tool_rounds=max_tool_rounds))


def test_answers_from_the_search_result():
    assert ask(1) == "answer from: passage for q"


def test_failed_search_raises():
    def failing(query):
        raise RuntimeError("search is down")

    with pytest.raises(AgentError, match="tool call failed"):
        ask(1, failing)


def test_tool_error_is_one_line():
    def failing(query):
        raise RuntimeError("search\n  is down")

    with pytest.raises(AgentError, match="search is down$"):
        ask(1, failing)


def test_empty_search_result_raises():
    with pytest.raises(AgentError, match="search returned nothing"):
        ask(1, lambda query: "")


def test_answer_that_only_names_a_source_raises(monkeypatch):
    async def reply(self, *, messages, stream, options, **kwargs):
        if any(c.type == "function_result" for m in messages for c in m.contents):
            content = Content.from_text("dev-environment.md")
        else:
            content = Content.from_function_call(
                call_id="call-1", name="search_docs", arguments={"query": "q"}
            )
        return ChatResponse(messages=[Message(role="assistant", contents=[content])])

    monkeypatch.setattr(FakeClient, "_inner_get_response", reply)

    with pytest.raises(AgentError, match="only names its sources"):
        ask(1)


def test_a_cut_off_answer_raises(monkeypatch):
    original = FakeClient._inner_get_response

    async def cut(self, **kwargs):
        response = await original(self, **kwargs)
        if response.messages[0].contents[0].type == "text":
            response.finish_reason = "length"
        return response

    monkeypatch.setattr(FakeClient, "_inner_get_response", cut)

    with pytest.raises(AgentError, match="cut off"):
        ask(1)


@pytest.mark.parametrize(("provider", "limit"), [("cloudflare", 512), ("ollama", None)])
def test_output_limit_is_set_for_cloudflare_only(provider, limit):
    config = AppConfig.model_validate({"llm": {"provider": provider}})

    assert search_agent.output_limit(config) == limit


@pytest.mark.parametrize("max_tokens", [None, 512])
def test_the_output_limit_reaches_every_model_call(monkeypatch, max_tokens):
    original = FakeClient._inner_get_response
    seen = []

    async def record(self, **kwargs):
        seen.append(kwargs["options"].get("max_tokens"))
        return await original(self, **kwargs)

    monkeypatch.setattr(FakeClient, "_inner_get_response", record)

    asyncio.run(
        ask_agent(
            "question",
            FakeClient(1),
            lambda query: "passage",
            max_tool_rounds=3,
            max_tokens=max_tokens,
        )
    )

    assert seen == [max_tokens] * 2


def test_one_empty_search_of_two_is_accepted():
    passages = iter(["", "passage"])

    assert ask(2, lambda query: next(passages)) == "answer from: passage"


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


class TimingOutClient(FakeClient):
    async def _inner_get_response(self, **kwargs):
        raise ChatClientException("request failed") from TimeoutError()


def test_failed_model_request_raises_without_an_empty_detail():
    with pytest.raises(AgentError, match=r"model request failed \(TimeoutError\)$"):
        asyncio.run(ask_agent("question", TimingOutClient(0), lambda query: "", max_tool_rounds=3))


@pytest.mark.parametrize("provider", ["ollama", "cloudflare"])
def test_unreachable_model_raises(monkeypatch, provider):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    config = AppConfig()
    config.llm.provider = provider
    client = build_client(config)
    if provider == "cloudflare":
        # build_client has no base URL setting, so point the built client at a closed port.
        client.client = client.client.with_options(base_url="http://127.0.0.1:9", max_retries=0)

    with pytest.raises(AgentError, match="model request failed"):
        asyncio.run(ask_agent("question", client, lambda query: "", max_tool_rounds=3))


class OneCallClient(FakeClient):
    """Makes one tool call with the given name and arguments, then answers."""

    def __init__(self, name, arguments):
        super().__init__(1)
        self.name = name
        self.arguments = arguments

    async def _inner_get_response(self, **kwargs):
        if self.calls:
            return await super()._inner_get_response(**kwargs)
        self.calls += 1
        content = Content.from_function_call(
            call_id="call-1", name=self.name, arguments=self.arguments
        )
        return ChatResponse(messages=[Message(role="assistant", contents=[content])])


def ask_with_call(name, arguments):
    """Returns the answer and the queries the search received."""
    queries = []

    def search(query):
        queries.append(query)
        return "passage"

    client = OneCallClient(name, arguments)
    answer = asyncio.run(ask_agent("question", client, search, max_tool_rounds=3))
    return answer, queries


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("delete_docs", {"query": "q"}),
        ("search_docs", {}),
        ("search_docs", {"query": 5}),
        ("search_docs", '{"query": '),
    ],
    ids=["unknown-tool", "missing-query", "non-string-query", "malformed-json"],
)
def test_invalid_tool_call_raises(name, arguments):
    with pytest.raises(AgentError, match="tool call failed"):
        ask_with_call(name, arguments)


def test_extra_tool_argument_is_ignored():
    answer, queries = ask_with_call("search_docs", {"query": "q", "limit": 5})

    assert answer == "answer from: passage"
    assert queries == ["q"]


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


def test_search_keeps_other_braces_in_the_source_format(monkeypatch):
    chunk = Chunk(id="1", text="passage {a}", source_id="doc.md", chunk_index=0, metadata={})
    monkeypatch.setattr(search_agent, "retrieve_chunks", lambda *args: [chunk])
    config = AppConfig()
    config.llm.prompt.source_format = '{"file": "{source}"} {text}'

    assert build_search(None, config)("q") == '{"file": "doc.md"} passage {a}'
