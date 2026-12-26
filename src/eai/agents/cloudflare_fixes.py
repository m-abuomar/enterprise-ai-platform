"""Workarounds for Granite micro tool calls on Workers AI, found in 3.1.2 (X3).

The tool arguments arrive JSON-encoded twice, and a request is rejected when an assistant
message with tool calls has no "content". Neither connector handles this by itself.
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


def fix_response(data, in_function: bool = False):
    """Fixes "arguments" anywhere in a raw response. Under "function" (the OpenAI shape)
    they stay a string; in the flat {"name", "arguments"} shape they become an object."""
    if isinstance(data, list):
        return [fix_response(item) for item in data]
    if not isinstance(data, dict):
        return data
    fixed = {key: fix_response(value, key == "function") for key, value in data.items()}
    if "name" in fixed and "arguments" in fixed:
        convert = encode_once if in_function else decode_arguments
        fixed["arguments"] = convert(fixed["arguments"])
    return fixed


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
