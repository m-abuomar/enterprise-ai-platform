"""In-memory tests for the hello MCP server (Story 2.1.4).

No subprocess and no port: the SDK client talks to the server object directly.
The assertions use stable fragments only (the validation text carries a pydantic version URL).
"""

import asyncio

from mcp import Client, MCPError

from labs.mcp_hello_server import mcp


def with_client(action):
    async def go():
        async with Client(mcp) as client:
            return await action(client)

    return asyncio.run(go())


def test_lists_the_two_tools():
    result = with_client(lambda c: c.list_tools())

    assert {tool.name for tool in result.tools} == {"add", "fail"}


def test_add_returns_the_sum():
    result = with_client(lambda c: c.call_tool("add", {"a": 1, "b": 2}))

    assert result.is_error is False
    assert result.structured_content == {"result": 3}


def test_add_rejects_a_wrong_type():
    result = with_client(lambda c: c.call_tool("add", {"a": "x", "b": 2}))

    assert result.is_error is True
    assert "validation error" in result.content[0].text
    assert "valid integer" in result.content[0].text


def test_add_rejects_a_missing_argument():
    result = with_client(lambda c: c.call_tool("add", {"a": 1}))

    assert result.is_error is True
    assert "Field required" in result.content[0].text


def test_fail_reports_only_a_generic_message():
    result = with_client(lambda c: c.call_tool("fail", {}))

    assert result.is_error is True
    assert result.content[0].text == "Error executing tool fail"
    assert "deliberate" not in result.content[0].text


def test_unknown_tool_is_an_error_result():
    result = with_client(lambda c: c.call_tool("nope", {}))

    assert result.is_error is True
    assert result.content[0].text == "Unknown tool: nope"


def test_greeting_resource():
    result = with_client(lambda c: c.read_resource("greeting://world"))

    assert result.contents[0].text == "Hello, world!"


def test_unknown_resource_raises_invalid_params():
    # Catch inside the client block: an error that leaves it arrives wrapped in an ExceptionGroup.
    async def action(client):
        try:
            await client.read_resource("nothing://x")
        except MCPError as exc:
            return exc
        return None

    error = with_client(action)

    assert isinstance(error, MCPError)
    assert error.error.code == -32602


def test_empty_template_value_is_accepted():
    result = with_client(lambda c: c.read_resource("greeting://"))

    assert result.contents[0].text == "Hello, !"


def test_non_ascii_name():
    result = with_client(lambda c: c.read_resource("greeting://Zoë"))

    assert result.contents[0].text == "Hello, Zoë!"
