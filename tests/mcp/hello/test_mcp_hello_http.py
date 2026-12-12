"""HTTP (streamable-http) start, SIGTERM and stop test for the hello MCP server (Story 2.1.5).

The server runs as a child process on a free port, with the SDK client as the caller.
In HTTP mode stdout carries uvicorn access-log lines, so the test does not assert on it.
The tool, resource and error cases for HTTP are in test_mcp_hello_shared_cases.py.
"""

import asyncio

from mcp import Client

from tests.mcp.hello.hello_helpers import hello_http_server, hello_server_processes
from tests.mcp.support.mcp_test_helpers import port_is_open


def call(url, action):
    async def go():
        async with Client(url) as client:
            return await action(client)

    return asyncio.run(asyncio.wait_for(go(), 30))


def test_http_server_starts_serves_and_stops(tmp_path):
    before = hello_server_processes()
    with hello_http_server(tmp_path) as (proc, port, stderr_path):
        tools = call(f"http://127.0.0.1:{port}/mcp", lambda c: c.list_tools())
        assert {tool.name for tool in tools.tools} == {"add", "fail"}

    assert proc.poll() is not None
    assert port_is_open(port) is False
    assert hello_server_processes() == before
    assert "Application shutdown complete" in stderr_path.read_text()
