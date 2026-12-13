"""Raw JSON-RPC over HTTP for the hello MCP server: no SDK client in between (Story 2.1.6).

The server runs as a child process on a free port and the test posts the requests itself, using
the standard library. The stateless HTTP path needs params._meta on every request, and the
Mcp-Method and Mcp-Name headers must match the body. Observed with mcp 2.3.0, spec 2026-07-28.
Message texts and the Content-Type header are not asserted.
"""

import json
import urllib.error
import urllib.request

import pytest

from tests.mcp.hello.hello_helpers import hello_http_server, hello_server_processes
from tests.mcp.support.mcp_test_helpers import tool_call
from tests.mcp.support.response_decoding import decode_json_or_event_stream

VERSION = "2026-07-28"
META = {
    "io.modelcontextprotocol/protocolVersion": VERSION,
    "io.modelcontextprotocol/clientCapabilities": {},
}


def headers_for(method, name=None):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": VERSION,
    }
    if method is not None:
        headers["Mcp-Method"] = method
    if name is not None:
        headers["Mcp-Name"] = name
    return headers


def post(url, body, headers):
    """Return (status, lower-cased response header names, decoded JSON body)."""
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            status, resp_headers, raw = response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        status, resp_headers, raw = exc.code, exc.headers, exc.read()
    return status, {key.lower() for key in resp_headers}, decode_json_or_event_stream(raw)


@pytest.fixture(scope="module")
def raw_url(tmp_path_factory):
    before = hello_server_processes()
    with hello_http_server(tmp_path_factory.mktemp("mcp_http_raw")) as (_proc, port, _stderr):
        yield f"http://127.0.0.1:{port}/mcp"
    assert hello_server_processes() == before


def test_correct_requests_succeed_without_a_session(raw_url):
    add = tool_call(1, "add", {"a": 1, "b": 2}, meta=META)
    status, names, reply = post(raw_url, add, headers_for("tools/call", "add"))
    assert status == 200
    assert "mcp-session-id" not in names
    assert reply["id"] == 1
    assert reply["result"]["isError"] is False
    assert reply["result"]["structuredContent"] == {"result": 3}

    read = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "resources/read",
        "params": {"uri": "greeting://world", "_meta": META},
    }
    status, names, reply = post(raw_url, read, headers_for("resources/read", "greeting://world"))
    assert status == 200
    assert "mcp-session-id" not in names
    assert reply["id"] == 2
    assert reply["result"]["contents"][0]["text"] == "Hello, world!"


@pytest.mark.parametrize(
    ("meta", "method", "name", "code"),
    [
        pytest.param(META, None, "add", -32020, id="mcp-method-omitted"),
        pytest.param(META, "tools/call", "fail", -32020, id="mcp-name-wrong"),
        pytest.param(META, "tools/call", None, -32020, id="mcp-name-omitted"),
        pytest.param(None, "tools/call", "add", -32602, id="no-meta"),
    ],
)
def test_inconsistent_requests_are_rejected(raw_url, meta, method, name, code):
    body = tool_call(1, "add", {"a": 1, "b": 2}, meta=meta)
    status, _names, reply = post(raw_url, body, headers_for(method, name))
    assert status == 400
    assert reply["error"]["code"] == code
