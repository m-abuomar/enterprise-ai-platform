"""Tests for src/eai/agents/clients/providers/cloudflare.py."""

import asyncio
import json

import httpx
import pytest
from agent_framework import Content, Message

from eai.agents.clients.providers.cloudflare import CloudflareAgentClient
from eai.agents.common import AgentError
from eai.settings import AppConfig

ONCE = '{"query": "q"}'
TWICE = '"{\\"query\\": \\"q\\"}"'


def test_builds_a_client_for_the_account_and_timeout(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    config = AppConfig.model_validate({"llm": {"timeout": 7}})

    client = CloudflareAgentClient().build(config, "a-model")

    assert client.model == "a-model"
    assert str(client.client.base_url).endswith("/accounts/account/ai/v1/")
    assert client.client.timeout == 7


@pytest.mark.parametrize("missing", ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"])
def test_a_missing_credential_raises(monkeypatch, missing):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    monkeypatch.setenv(missing, "")

    with pytest.raises(AgentError, match="CLOUDFLARE_ACCOUNT_ID"):
        CloudflareAgentClient().build(AppConfig(), "a-model")


def test_has_an_output_limit():
    config = AppConfig.model_validate({"llm": {"max_tokens": 64}})

    assert CloudflareAgentClient().output_limit(config) == 64


# The tool call workarounds, through the built client with a fake HTTP transport.


def exchange(monkeypatch, messages, arguments=ONCE):
    """Send messages with the built client; the model answers with one tool call.

    Returns the request body that was sent and the response the client gave back.
    """
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    client = CloudflareAgentClient().build(AppConfig(), "a-model")
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        call = {
            "id": "call-1",
            "type": "function",
            "function": {"name": "search_docs", "arguments": arguments},
        }
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return httpx.Response(
            200,
            json={
                "id": "1",
                "object": "chat.completion",
                "created": 0,
                "model": "a-model",
                "choices": [{"index": 0, "finish_reason": "tool_calls", "message": message}],
            },
        )

    client.client = client.client.with_options(
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))
    )

    async def send():
        return await client.get_response(messages)

    response = asyncio.run(send())
    return sent[0], response


def tool_call_arguments(response):
    return [
        content.arguments
        for message in response.messages
        for content in message.contents
        if content.type == "function_call"
    ]


@pytest.mark.parametrize("arguments", [{"query": "q"}, ONCE, TWICE])
def test_tool_arguments_in_a_response_are_encoded_once(monkeypatch, arguments):
    _, response = exchange(monkeypatch, [Message("user", ["question"])], arguments)

    assert tool_call_arguments(response) == [ONCE]


@pytest.mark.parametrize("arguments", ['{"query": ', "plain text"])
def test_tool_arguments_that_are_not_json_are_kept(monkeypatch, arguments):
    _, response = exchange(monkeypatch, [Message("user", ["question"])], arguments)

    assert tool_call_arguments(response) == [arguments]


def test_a_request_has_content_on_an_assistant_tool_call(monkeypatch):
    call = Content.from_function_call(call_id="call-1", name="search_docs", arguments=ONCE)
    result = Content.from_function_result(call_id="call-1", result="found")
    history = [
        Message("user", ["question"]),
        Message("assistant", [call]),
        Message("tool", [result]),
    ]

    body, _ = exchange(monkeypatch, history)

    assistant = next(item for item in body["messages"] if item["role"] == "assistant")
    assert assistant["tool_calls"]
    assert assistant["content"] == ""
