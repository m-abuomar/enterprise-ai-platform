"""Workarounds for Granite micro tool calls on Workers AI, found in 3.1.2 (X3).

The tool arguments arrive JSON-encoded twice, and a request is rejected when an assistant
message with tool calls has no "content". The connector does not handle this by itself.
"""

import json


def decode_arguments(arguments):
    """Removes every layer of JSON encoding; anything that is not JSON is returned as is."""
    while isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            break
    return arguments


def encode_once(arguments):
    """The arguments as a JSON object encoded exactly once."""
    decoded = decode_arguments(arguments)
    return arguments if isinstance(decoded, str) else json.dumps(decoded)


def add_missing_content(message, prepared: list[dict]) -> list[dict]:
    """Agent Framework message_preparer hook."""
    for item in prepared:
        if item.get("role") == "assistant" and "tool_calls" in item:
            item.setdefault("content", "")
    return prepared


def fix_tool_arguments(message, contents: list) -> list:
    """Agent Framework response_parser hook."""
    for content in contents:
        if content.type == "function_call":
            content.arguments = encode_once(content.arguments)
    return contents
