"""Raw JSON-RPC over HTTP for the real MCP server: no SDK client in between (Story 2.2.5).

The server runs as a child process on a free port, pointed at the fixture collection, and the
test posts the requests itself with the standard library. The stateless HTTP path needs
params._meta on every request, and the Mcp-Method and Mcp-Name headers must match the body.
The same rules were observed on the hello server (2.1.6); the cases here repeat them on the
real server. Message texts and the Content-Type header are not asserted.
"""

import json
import urllib.error
import urllib.request

import pytest

from tests.mcp.server.mcp_server_fixture import COLLECTION, QUESTION, build_fixture_collection
from tests.mcp.server.real_server_helpers import real_http_server, real_server_processes
from tests.mcp.support.mcp_test_helpers import tool_call
from tests.mcp.support.response_decoding import decode_json_or_event_stream

pytestmark = pytest.mark.live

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
        with urllib.request.urlopen(request, timeout=60) as response:
            status, resp_headers, raw = response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        status, resp_headers, raw = exc.code, exc.headers, exc.read()
    return status, {key.lower() for key in resp_headers}, decode_json_or_event_stream(raw)


@pytest.fixture(scope="module")
def raw_url(tmp_path_factory):
    build_fixture_collection()
    before = real_server_processes()
    with real_http_server(tmp_path_factory.mktemp("mcp_real_raw"), collection=COLLECTION) as (
        _proc,
        port,
        _stderr,
    ):
        yield f"http://127.0.0.1:{port}/mcp"
    assert real_server_processes() == before


def test_tools_list_succeeds_without_a_session(raw_url):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": META}}
    status, names, reply = post(raw_url, body, headers_for("tools/list"))

    assert status == 200
    assert "mcp-session-id" not in names
    assert sorted(tool["name"] for tool in reply["result"]["tools"]) == ["ask", "search"]


def test_search_returns_the_known_chunk_first(raw_url):
    body = tool_call(2, "search", {"query": QUESTION, "k": 3, "doc_type": "primary"}, meta=META)
    status, names, reply = post(raw_url, body, headers_for("tools/call", "search"))

    assert status == 200
    assert "mcp-session-id" not in names
    assert reply["result"]["isError"] is False
    hits = reply["result"]["structuredContent"]["result"]
    assert len(hits) == 3
    assert hits[0]["source"] == "dev-environment.md"


def test_sources_resource_is_read_as_json(raw_url):
    body = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "resources/read",
        "params": {"uri": "eai://sources", "_meta": META},
    }
    status, names, reply = post(raw_url, body, headers_for("resources/read", "eai://sources"))

    assert status == 200
    assert "mcp-session-id" not in names
    item = reply["result"]["contents"][0]
    assert item["mimeType"] == "application/json"
    assert len(json.loads(item["text"])) == 6


@pytest.mark.parametrize(
    ("meta", "method", "name", "code"),
    [
        pytest.param(META, None, "search", -32020, id="mcp-method-omitted"),
        pytest.param(META, "tools/call", "ask", -32020, id="mcp-name-wrong"),
        pytest.param(META, "tools/call", None, -32020, id="mcp-name-omitted"),
        pytest.param(None, "tools/call", "search", -32602, id="no-meta"),
    ],
)
def test_inconsistent_requests_are_rejected(raw_url, meta, method, name, code):
    body = tool_call(4, "search", {"query": QUESTION}, meta=meta)
    status, _names, reply = post(raw_url, body, headers_for(method, name))

    assert status == 400
    assert reply["error"]["code"] == code


def test_search_with_an_empty_doc_type_matches_an_omitted_one(raw_url):
    sources = {}
    for label, arguments in (
        ("empty", {"query": QUESTION, "k": 3, "doc_type": ""}),
        ("omitted", {"query": QUESTION, "k": 3}),
    ):
        body = tool_call(4, "search", arguments, meta=META)
        status, names, reply = post(raw_url, body, headers_for("tools/call", "search"))

        assert status == 200
        assert reply["result"]["isError"] is False
        hits = reply["result"]["structuredContent"]["result"]
        assert len(hits) == 3
        sources[label] = [hit["source"] for hit in hits]

    assert sources["empty"] == sources["omitted"]
