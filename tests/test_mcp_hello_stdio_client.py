"""Tests for the hello MCP server through the SDK's stdio client (Story 2.1.5).

The client starts the server as a subprocess. Process checks use the shared /proc helper.
"""

import asyncio
import sys
from pathlib import Path

import pytest
from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.mcp_process_helpers import hello_server_processes

REPO_ROOT = Path(__file__).resolve().parents[1]
PARAMS = StdioServerParameters(
    command=sys.executable, args=["-m", "labs.mcp_hello_server"], cwd=REPO_ROOT
)


def call(action):
    """Run the action in one stdio session; check that no server is left afterwards."""

    async def go():
        async with Client(stdio_client(PARAMS)) as client:
            return await action(client)

    before = hello_server_processes()
    result = asyncio.run(asyncio.wait_for(go(), 30))
    assert hello_server_processes() == before
    return result


def leaf_exceptions(exc):
    if hasattr(exc, "exceptions"):  # an exception group; the built-in name needs ruff target 3.11
        for sub in exc.exceptions:
            yield from leaf_exceptions(sub)
    else:
        yield exc


def test_stdio_client_tools_and_error_results():
    async def action(client):
        tools = await client.list_tools()
        good = await client.call_tool("add", {"a": 1, "b": 2})
        wrong = await client.call_tool("add", {"a": "x", "b": 2})
        missing = await client.call_tool("add", {"a": 1})
        unknown = await client.call_tool("nope", {})
        failed = await client.call_tool("fail", {})
        return tools, good, wrong, missing, unknown, failed

    tools, good, wrong, missing, unknown, failed = call(action)

    assert {tool.name for tool in tools.tools} == {"add", "fail"}
    assert good.is_error is False
    assert good.structured_content == {"result": 3}
    assert wrong.is_error is True
    assert "valid integer" in wrong.content[0].text
    assert missing.is_error is True
    assert "Field required" in missing.content[0].text
    assert unknown.is_error is True
    assert unknown.content[0].text == "Unknown tool: nope"
    assert failed.is_error is True
    assert failed.content[0].text == "Error executing tool fail"
    assert "deliberate" not in failed.content[0].text


def test_stdio_client_resources():
    async def action(client):
        greeting = await client.read_resource("greeting://world")
        try:
            await client.read_resource("nothing://x")
        except MCPError as exc:
            return greeting, exc
        return greeting, None

    greeting, error = call(action)

    assert greeting.contents[0].text == "Hello, world!"
    assert isinstance(error, MCPError)
    assert error.error.code == -32602


def test_stdio_unknown_resource_escaping_the_client_block_is_wrapped():
    # Characterization test: records how mcp 2.3.0 behaves, so an SDK change shows up here.
    before = hello_server_processes()

    async def go():
        async with Client(stdio_client(PARAMS)) as client:
            await client.read_resource("nothing://x")

    with pytest.raises(Exception) as info:
        asyncio.run(asyncio.wait_for(go(), 30))

    assert hasattr(info.value, "exceptions")  # a (nested) exception group, not a bare MCPError
    leaves = list(leaf_exceptions(info.value))
    assert len(leaves) == 1
    assert isinstance(leaves[0], MCPError)
    assert leaves[0].error.code == -32602
    assert hello_server_processes() == before
