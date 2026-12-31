"""Tests for the stdio launcher of the MCP consumer (Story 2.3.3).

The pure mapping is tested with made-up exceptions. The two process tests use a child that is
not the server (one prints a line and exits, one sleeps), so they need no Ollama, no Chroma
and no 30 s start-up. Exit codes are literals on purpose.
"""

import asyncio
import sys
import time

import pytest
from mcp import MCPError, StdioServerParameters

from eai.mcp.client.consumer import ConsumerTimeout, ServerStartFailed, ToolFailed
from eai.mcp.client.transport.base import get_connection
from eai.mcp.client.transport.connections.stdio import StdioConnection, stderr_tail
from tests.mcp.support.mcp_test_helpers import find_processes

QUESTION = "Should I create a venv inside the Dev Container?"


class Group(Exception):
    """Stands in for an exception group: the launcher only reads `.exceptions`."""

    def __init__(self, *exceptions):
        super().__init__("group")
        self.exceptions = exceptions


def translate_failure(exc, stderr_text, start_timeout, started):
    """The mapping as one call: a connection that captured `stderr_text`, then translate."""
    connection = StdioConnection()
    connection.stderr_text = stderr_text
    return connection.translate_failure(exc, start_timeout, started)


def test_connection_closed_becomes_exit_3_with_the_server_stderr():
    stderr = (
        "INFO:eai.mcp.server:starting\nERROR:eai.mcp.server:cannot start: NotFoundError: gone\n"
    )
    wrapped = Group(Group(MCPError(-32000, "Connection closed")))
    failure = translate_failure(wrapped, stderr, 150.0, started=False)
    assert isinstance(failure, ServerStartFailed)
    assert failure.exit_code == 3
    assert "Connection closed" in str(failure)
    assert "cannot start: NotFoundError: gone" in str(failure)


def test_a_timeout_before_the_connect_becomes_exit_4_and_names_the_limit():
    failure = translate_failure(TimeoutError(), "", 5.0, started=False)
    assert isinstance(failure, ConsumerTimeout)
    assert failure.exit_code == 4
    assert str(failure) == "the server did not start within 5 s"


def test_a_timeout_after_the_connect_is_not_called_a_start_timeout():
    assert translate_failure(TimeoutError(), "", 5.0, started=True) is None


def test_a_consumer_error_inside_groups_is_returned_as_it_is():
    error = ToolFailed("Error executing tool ask: boom")
    assert translate_failure(Group(Group(error)), "", 150.0, started=True) is error


def test_an_unrelated_exception_is_not_recognised():
    assert translate_failure(ValueError("x"), "", 150.0, started=True) is None


def test_the_stderr_tail_keeps_the_last_15_non_empty_lines():
    text = "\n".join(f"line {n}" for n in range(1, 31)) + "\n\n"
    tail = stderr_tail(text).splitlines()
    assert tail[0] == "line 16"
    assert tail[-1] == "line 30"
    assert len(tail) == 15


def child(code):
    return StdioServerParameters(command=sys.executable, args=["-c", code])


def test_a_child_that_dies_shows_its_stderr_and_exits_3():
    params = child("import sys; sys.stderr.write('boom from the child\\n'); sys.exit(1)")
    with pytest.raises(ServerStartFailed) as caught:
        asyncio.run(asyncio.wait_for(StdioConnection(params=params).ask(QUESTION), 60))
    assert caught.value.exit_code == 3
    assert "Connection closed" in str(caught.value)
    assert "boom from the child" in str(caught.value)


def test_a_child_that_never_answers_hits_the_start_limit_and_is_not_left_running():
    params = child("import time; time.sleep(987)")
    with pytest.raises(ConsumerTimeout) as caught:
        connection = StdioConnection(params=params)
        asyncio.run(asyncio.wait_for(connection.ask(QUESTION, start_timeout=1.0), 60))
    assert caught.value.exit_code == 4
    assert str(caught.value) == "the server did not start within 1 s"
    deadline = time.time() + 5
    while find_processes("sleep(987)") and time.time() < deadline:
        time.sleep(0.2)
    assert find_processes("sleep(987)") == []


def test_the_stdio_connection_is_registered_under_the_name_stdio():
    assert type(get_connection("stdio")) is StdioConnection


def test_the_params_setting_reaches_the_stdio_connection():
    params = child("pass")
    assert get_connection("stdio", params=params).params is params
