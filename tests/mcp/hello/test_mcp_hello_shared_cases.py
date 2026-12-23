"""The same cases against every way of reaching the hello MCP server (Story 2.1.6).

Backends: the server object in memory, a stdio subprocess started by the SDK client, and a
streamable-http server started by the test. The notes claim the results are the same across
transports; running one set of cases against all three tests that claim directly.
"""

import asyncio
import sys

import pytest
from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from eai.mcp.client.consumer import exception_leaves
from labs.mcp.hello.mcp_hello_server import mcp
from tests.mcp.hello.hello_helpers import hello_http_server, hello_server_processes
from tests.support.paths import REPO_ROOT

PARAMS = StdioServerParameters(
    command=sys.executable, args=["-m", "labs.mcp.hello.mcp_hello_server"], cwd=REPO_ROOT
)


# A URI that matches no resource and no template of the hello server.
UNKNOWN_URI = "nothing://x"


@pytest.fixture(scope="module")
def http_url(tmp_path_factory):
    before = hello_server_processes()
    with hello_http_server(tmp_path_factory.mktemp("mcp_http")) as (_proc, port, _stderr):
        yield f"http://127.0.0.1:{port}/mcp"
    assert hello_server_processes() == before


@pytest.fixture(params=["memory", "stdio", "http"])
def open_client(request):
    """A function that returns a new client for the chosen backend."""
    if request.param == "memory":
        yield lambda: Client(mcp)
    elif request.param == "stdio":
        before = hello_server_processes()
        yield lambda: Client(stdio_client(PARAMS))
        assert hello_server_processes() == before
    else:
        url = request.getfixturevalue("http_url")  # starts the HTTP server only for this case
        yield lambda: Client(url)


def run(open_client, action):
    async def go():
        async with open_client() as client:
            return await action(client)

    return asyncio.run(asyncio.wait_for(go(), 30))


def test_tools_and_error_results(open_client):
    async def action(client):
        tools = await client.list_tools()
        good = await client.call_tool("add", {"a": 1, "b": 2})
        wrong = await client.call_tool("add", {"a": "x", "b": 2})
        missing = await client.call_tool("add", {"a": 1})
        unknown = await client.call_tool("nope", {})
        failed = await client.call_tool("fail", {})
        return tools, good, wrong, missing, unknown, failed

    tools, good, wrong, missing, unknown, failed = run(open_client, action)

    assert {tool.name for tool in tools.tools} == {"add", "fail"}
    assert good.is_error is False
    assert good.structured_content == {"result": 3}
    assert wrong.is_error is True
    assert "validation error" in wrong.content[0].text
    assert "valid integer" in wrong.content[0].text
    assert missing.is_error is True
    assert "Field required" in missing.content[0].text
    assert unknown.is_error is True
    assert unknown.content[0].text == "Unknown tool: nope"
    assert failed.is_error is True
    assert failed.content[0].text == "Error executing tool fail"
    assert "deliberate" not in failed.content[0].text


def test_resources(open_client):
    async def action(client):
        greeting = await client.read_resource("greeting://world")
        empty = await client.read_resource("greeting://")
        non_ascii = await client.read_resource("greeting://Zoë")
        try:
            await client.read_resource(UNKNOWN_URI)
        except MCPError as exc:
            return greeting, empty, non_ascii, exc
        return greeting, empty, non_ascii, None

    greeting, empty, non_ascii, error = run(open_client, action)

    assert greeting.contents[0].text == "Hello, world!"
    assert empty.contents[0].text == "Hello, !"
    assert non_ascii.contents[0].text == "Hello, Zoë!"
    assert isinstance(error, MCPError)
    assert error.error.code == -32602


def test_unknown_resource_escaping_the_client_block_is_wrapped(open_client):
    # Characterization test: records how mcp 2.3.0 behaves, so an SDK change shows up here.
    async def action(client):
        await client.read_resource(UNKNOWN_URI)

    with pytest.raises(Exception) as info:
        run(open_client, action)

    assert hasattr(info.value, "exceptions")  # a (nested) exception group, not a bare MCPError
    leaves = list(exception_leaves(info.value))
    assert len(leaves) == 1
    assert isinstance(leaves[0], MCPError)
    assert leaves[0].error.code == -32602
