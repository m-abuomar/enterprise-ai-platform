"""The Cloudflare tool call workarounds, without a model."""

import pytest
from agent_framework import Content

from eai.agents.clients.cloudflare_tool_calls import (
    add_missing_content,
    decode_arguments,
    encode_once,
    fix_tool_arguments,
)

ONCE = '{"query": "q"}'
TWICE = '"{\\"query\\": \\"q\\"}"'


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
