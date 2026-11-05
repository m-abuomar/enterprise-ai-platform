"""HTTP (streamable-http) subprocess tests for the hello MCP server (Story 2.1.5).

Each server runs as a child process on a free port, with the SDK client as the caller.
Process checks read /proc (Linux only), because the app image has no pgrep or ps.
In HTTP mode stdout carries uvicorn access-log lines, so these tests do not assert on it.
"""

import asyncio
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from mcp import Client, MCPError

REPO_ROOT = Path(__file__).resolve().parents[1]


def hello_server_processes():
    """Return (pid, command line) for every running hello server, except this process."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        command = raw.replace(b"\0", b" ").decode(errors="replace")
        if "labs.mcp_hello_server" in command:
            found.append((entry.name, command))
    return found


def free_port():
    """Ask the OS for a free port. Another process could take it before the server does."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_is_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def wait_for_port(port, proc, stderr_path, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            pytest.fail(f"server exited early with {proc.returncode}: {stderr_path.read_text()}")
        if port_is_open(port):
            return
        time.sleep(0.2)
    pytest.fail(f"port {port} did not open within {timeout} s: {stderr_path.read_text()}")


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@contextmanager
def hello_http_server(tmp_path):
    """Run the server on a free port; yield (process, port, stderr file); always stop it."""
    port = free_port()
    stderr_path = tmp_path / f"server_{port}_stderr.txt"
    with stderr_path.open("w") as stderr_file:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "labs.mcp_hello_server",
                "--transport",
                "streamable-http",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
            cwd=REPO_ROOT,
        )
        try:
            wait_for_port(port, proc, stderr_path)
            yield proc, port, stderr_path
        finally:
            stop(proc)


def call(url, action):
    async def go():
        async with Client(url) as client:
            return await action(client)

    return asyncio.run(asyncio.wait_for(go(), 30))


def leaf_exceptions(exc):
    if hasattr(exc, "exceptions"):  # an exception group; the built-in name needs ruff target 3.11
        for sub in exc.exceptions:
            yield from leaf_exceptions(sub)
    else:
        yield exc


@pytest.fixture(scope="module")
def http_url(tmp_path_factory):
    before = hello_server_processes()
    with hello_http_server(tmp_path_factory.mktemp("mcp_http")) as (_proc, port, _stderr):
        yield f"http://127.0.0.1:{port}/mcp"
    assert hello_server_processes() == before


def test_http_server_starts_serves_and_stops(tmp_path):
    before = hello_server_processes()
    with hello_http_server(tmp_path) as (proc, port, stderr_path):
        tools = call(f"http://127.0.0.1:{port}/mcp", lambda c: c.list_tools())
        assert {tool.name for tool in tools.tools} == {"add", "fail"}

    assert proc.poll() is not None
    assert port_is_open(port) is False
    assert hello_server_processes() == before
    assert "Application shutdown complete" in stderr_path.read_text()


def test_http_tools_and_error_results(http_url):
    async def action(client):
        good = await client.call_tool("add", {"a": 1, "b": 2})
        wrong = await client.call_tool("add", {"a": "x", "b": 2})
        missing = await client.call_tool("add", {"a": 1})
        unknown = await client.call_tool("nope", {})
        failed = await client.call_tool("fail", {})
        return good, wrong, missing, unknown, failed

    good, wrong, missing, unknown, failed = call(http_url, action)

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


def test_http_resources(http_url):
    async def action(client):
        greeting = await client.read_resource("greeting://world")
        try:
            await client.read_resource("nothing://x")
        except MCPError as exc:
            return greeting, exc
        return greeting, None

    greeting, error = call(http_url, action)

    assert greeting.contents[0].text == "Hello, world!"
    assert isinstance(error, MCPError)
    assert error.error.code == -32602


def test_http_unknown_resource_escaping_the_client_block_is_wrapped(http_url):
    # Characterization test: records how mcp 2.3.0 behaves, so an SDK change shows up here.
    async def go():
        async with Client(http_url) as client:
            await client.read_resource("nothing://x")

    with pytest.raises(Exception) as info:
        asyncio.run(asyncio.wait_for(go(), 30))

    assert hasattr(info.value, "exceptions")  # a (nested) exception group, not a bare MCPError
    leaves = list(leaf_exceptions(info.value))
    assert len(leaves) == 1
    assert isinstance(leaves[0], MCPError)
    assert leaves[0].error.code == -32602
