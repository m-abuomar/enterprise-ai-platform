"""The ask time limit through the real server over HTTP, with a slow model stub (Story 2.6.3).

The server runs with --ask-time-limit 1 and the model stub holds every answer for 8 s. The
client must get the error at about 1 s, the model call must still reach the stub afterwards
(the thread is not stopped), and a second ask must be refused while that thread is running.
The server set-up is awaited first with a search call, so the 1 s is not spent on it. The
requests are posted with the standard library; only status codes and the error texts the
server itself writes are asserted.
"""

import json
import time
import urllib.error
import urllib.request

import pytest

from tests.mcp.server.mcp_server_fixture import COLLECTION, QUESTION, build_fixture_collection
from tests.mcp.server.real_server_helpers import (
    REAL_SERVER_START_TIMEOUT,
    real_http_server,
    real_server_processes,
)
from tests.mcp.support.mcp_test_helpers import tool_call
from tests.mcp.support.ollama_stub import ollama_stub
from tests.mcp.support.response_decoding import decode_json_or_event_stream

pytestmark = pytest.mark.live

VERSION = "2026-07-28"
META = {
    "io.modelcontextprotocol/protocolVersion": VERSION,
    "io.modelcontextprotocol/clientCapabilities": {},
}
STUB_DELAY = 8.0


def call_tool(url, name, arguments, timeout):
    """Return (HTTP status, decoded reply) for one tools/call."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": VERSION,
        "Mcp-Method": "tools/call",
        "Mcp-Name": name,
    }
    body = tool_call(1, name, arguments, meta=META)
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    return status, decode_json_or_event_stream(raw)


def error_text(reply):
    return reply["result"]["content"][0]["text"]


def wait_until(condition, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


def test_the_client_gets_the_time_limit_error_while_the_model_call_goes_on(tmp_path, monkeypatch):
    build_fixture_collection()
    before = real_server_processes()
    asking = {"question": QUESTION, "k": 2, "doc_type": "primary"}

    with ollama_stub(delay=STUB_DELAY) as (stub_url, requests):
        monkeypatch.setenv("OLLAMA_HOST", stub_url)
        with real_http_server(
            tmp_path, collection=COLLECTION, extra_args=["--ask-time-limit", "1"]
        ) as (_proc, port, _stderr):
            url = f"http://127.0.0.1:{port}/mcp"

            warm_status, warm = call_tool(
                url, "search", {"query": QUESTION, "k": 1}, REAL_SERVER_START_TIMEOUT
            )

            began = time.monotonic()
            first_status, first = call_tool(url, "ask", asking, 60)
            first_elapsed = time.monotonic() - began

            reached_model = wait_until(lambda: len(requests) == 1, 60)

            second_status, second = call_tool(url, "ask", asking, 60)

    assert warm_status == 200
    assert warm["result"]["isError"] is False
    assert first_status == 200
    assert first["result"]["isError"] is True
    assert "took longer than 1 s" in error_text(first)
    assert first_elapsed < STUB_DELAY - 2  # well before the stub would have answered
    assert reached_model  # the model call went on after the client had its error
    assert second_status == 200
    assert second["result"]["isError"] is True
    assert "an ask is still running" in error_text(second)
    assert len(requests) == 1  # the refused ask never reached the model
    assert real_server_processes() == before
