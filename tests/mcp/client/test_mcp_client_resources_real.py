"""Resource listing and reading through the consumer's connections, against the real server.

The real server runs over stdio (started by the connection) and over streamable HTTP (started
by the test) on the fixture collection (Story 2.4.3). Resource reads never call the model;
OLLAMA_HOST points at a closed port anyway, so a stray model call would fail loudly.
"""

import asyncio
import json
import time

import pytest

from eai.mcp.client.consumer import ToolFailed
from eai.mcp.client.transport.connections.stdio import StdioConnection
from eai.mcp.client.transport.connections.streamable_http import HttpConnection
from tests.mcp.server.mcp_server_fixture import (
    COLLECTION,
    build_fixture_collection,
    fixture_server_params,
)
from tests.mcp.server.real_server_helpers import (
    TIMEOUT_SECONDS,
    real_http_server,
    real_server_processes,
)

pytestmark = pytest.mark.live

CLOSED_PORT_HOST = "http://127.0.0.1:1"
UNKNOWN_URI = "eai://nope"


def assert_no_leftover_server(before):
    """Wait a little for the child to go, then check no new server process is running."""
    deadline = time.monotonic() + 30
    while real_server_processes() != before and time.monotonic() < deadline:
        time.sleep(0.5)
    assert real_server_processes() == before


def stdio_connection():
    return StdioConnection(params=fixture_server_params(ollama_host=CLOSED_PORT_HOST))


def test_listing_and_reading_over_stdio_return_the_fixture_resources():
    build_fixture_collection()
    before = real_server_processes()

    async def go():
        listing = await stdio_connection().list_resources()
        sources = await stdio_connection().read_resource("eai://sources")
        return listing, sources

    listing, sources = asyncio.run(asyncio.wait_for(go(), TIMEOUT_SECONDS))

    assert "eai://sources" in listing.resources
    assert "eai://chunks" in listing.resources
    assert "eai://sources/type/{doc_type}" in listing.templates
    json.loads(sources)
    assert "dev-environment.md" in sources
    assert_no_leftover_server(before)


def test_an_unknown_uri_over_stdio_exits_1_with_the_server_message():
    build_fixture_collection()
    before = real_server_processes()

    async def go():
        return await stdio_connection().read_resource(UNKNOWN_URI)

    with pytest.raises(ToolFailed) as info:
        asyncio.run(asyncio.wait_for(go(), TIMEOUT_SECONDS))

    assert info.value.exit_code == 1
    assert UNKNOWN_URI in str(info.value)
    assert_no_leftover_server(before)


def test_listing_reading_and_an_unknown_uri_over_http(tmp_path, monkeypatch):
    build_fixture_collection()
    before = real_server_processes()

    async def go(port):
        url = f"http://127.0.0.1:{port}/mcp"
        listing = await HttpConnection(url).list_resources()
        sources = await HttpConnection(url).read_resource("eai://sources")
        try:
            await HttpConnection(url).read_resource(UNKNOWN_URI)
        except ToolFailed as exc:
            failed = exc
        else:
            failed = None
        return listing, sources, failed

    monkeypatch.setenv("OLLAMA_HOST", CLOSED_PORT_HOST)
    with real_http_server(tmp_path, collection=COLLECTION) as (_proc, port, _stderr):
        listing, sources, failed = asyncio.run(asyncio.wait_for(go(port), TIMEOUT_SECONDS))

    assert "eai://sources" in listing.resources
    assert "eai://chunks" in listing.resources
    assert "eai://sources/type/{doc_type}" in listing.templates
    json.loads(sources)
    assert "dev-environment.md" in sources
    assert failed is not None
    assert failed.exit_code == 1
    assert UNKNOWN_URI in str(failed)
    assert_no_leftover_server(before)
