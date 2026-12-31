"""Host and Origin checks when the real server binds 0.0.0.0 (Story 2.6.3).

2.6.2 measured that with --host 0.0.0.0 the SDK turns its DNS-rebinding check off, so any
Host header reached the server. The server now passes its own settings, so the check stays on
for a 0.0.0.0 bind. The server runs as a child process on a free port; the requests are posted
with the standard library, and the Host header is set by hand where a case needs another one.
Only status codes are asserted, not message texts.
"""

import json
import urllib.error
import urllib.request

import pytest

from tests.mcp.server.mcp_server_fixture import COLLECTION, build_fixture_collection
from tests.mcp.server.real_server_helpers import real_http_server, real_server_processes

pytestmark = pytest.mark.live

VERSION = "2026-07-28"
META = {
    "io.modelcontextprotocol/protocolVersion": VERSION,
    "io.modelcontextprotocol/clientCapabilities": {},
}


def tools_list_status(url, extra_headers=None):
    """POST tools/list and return the HTTP status. extra_headers replace the defaults
    (urllib adds Host itself unless one is given)."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": VERSION,
        "Mcp-Method": "tools/list",
    }
    headers.update(extra_headers or {})
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": META}}
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


@pytest.fixture(scope="module")
def any_interface_url(tmp_path_factory):
    build_fixture_collection()
    before = real_server_processes()
    with real_http_server(
        tmp_path_factory.mktemp("mcp_real_host"), collection=COLLECTION, host="0.0.0.0"
    ) as (_proc, port, _stderr):
        yield f"http://127.0.0.1:{port}/mcp"
    assert real_server_processes() == before


def test_loopback_host_is_answered(any_interface_url):
    # urllib sends Host: 127.0.0.1:<port>, which the allowed list must accept
    assert tools_list_status(any_interface_url) == 200


def test_foreign_host_gets_421(any_interface_url):
    assert tools_list_status(any_interface_url, {"Host": "example.com"}) == 421


def test_foreign_origin_gets_403(any_interface_url):
    assert tools_list_status(any_interface_url, {"Origin": "http://example.com"}) == 403
