"""Tests for src/eai/agents/clients/providers/cloudflare.py."""

import pytest
from agent_framework import Content

from eai.agents.clients.providers.cloudflare import (
    CloudflareAgentClient,
    add_missing_content,
    decode_arguments,
    encode_once,
    fix_tool_arguments,
)
from eai.agents.common import AgentError
from eai.llm.providers.cloudflare import MAX_TOKENS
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
    assert CloudflareAgentClient().output_limit(AppConfig()) == MAX_TOKENS


# The tool call workarounds, without a model.


@pytest.mark.parametrize("arguments", [{"query": "q"}, ONCE, TWICE])
def test_arguments_are_decoded_and_encoded_once(arguments):
    assert decode_arguments(arguments) == {"query": "q"}
    assert encode_once(arguments) == ONCE


@pytest.mark.parametrize("arguments", ['{"query": ', "plain text"])
def test_arguments_that_are_not_json_are_kept(arguments):
    assert decode_arguments(arguments) == arguments
    assert encode_once(arguments) == arguments


def test_missing_content_is_added_to_assistant_tool_calls_only():
    prepared = [
        {"role": "assistant", "tool_calls": []},
        {"role": "assistant", "tool_calls": [], "content": "text"},
        {"role": "user"},
    ]

    result = add_missing_content(None, prepared)

    assert [item.get("content") for item in result] == ["", "text", None]


def test_function_call_arguments_are_fixed():
    call = Content.from_function_call(call_id="call-1", name="search_docs", arguments=TWICE)
    text = Content.from_text(TWICE)

    fix_tool_arguments(None, [call, text])

    assert call.arguments == ONCE
    assert text.text == TWICE
