"""The same cases against every way of reaching the real MCP server (Story 2.2.5).

Backends: the server object in memory (a real context on the fixture collection), a stdio
subprocess started by the SDK client, and a streamable-http server started by the test. Each
backend runs ONE session in a module-scoped fixture, because a real server start takes 30 to
50 s; every test then checks that backend's collected results. All three backends read the
fixture collection, never the production one.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.mcp_server_fixture import COLLECTION, DEV_CHUNK_ID, QUESTION, build_fixture_collection
from tests.mcp_test_helpers import real_http_server, real_server_processes

pytestmark = pytest.mark.live

SRC = Path(__file__).resolve().parents[1] / "src"
TIMEOUT_SECONDS = 300  # a guess: one real server start is 30 to 50 s


SOURCE_NAMES = [
    "astronomy.md",
    "cooking.md",
    "dev-environment.md",
    "gardening.md",
    "ml-fundamentals.md",
    "process-overview.md",
]


async def _read(client, uri):
    """The read result, or the MCPError it raised (caught inside the client block)."""
    try:
        return await client.read_resource(uri)
    except MCPError as exc:
        return exc


async def _collect(client):
    out = {}
    listed = await client.list_tools()
    out["tools"] = sorted(tool.name for tool in listed.tools)
    out["version"] = client.server_info.version
    out["search"] = await client.call_tool(
        "search", {"query": QUESTION, "k": 3, "doc_type": "primary"}
    )
    out["bad_doc_type"] = await client.call_tool("search", {"query": QUESTION, "doc_type": "all"})
    out["too_many"] = await client.call_tool("search", {"query": QUESTION, "k": 51})
    for key, uri in {
        "sources": "eai://sources",
        "sources_meta": "eai://sources/type/meta",
        "source_one": "eai://sources/source/dev-environment.md",
        "chunks": "eai://chunks",
        "chunks_meta": "eai://chunks/type/meta",
        "chunks_source": "eai://chunks/source/dev-environment.md",
        "chunk_index": "eai://chunks/source/dev-environment.md/0",
        "chunk_id": f"eai://chunks/chunk/{DEV_CHUNK_ID}",
        "chunk_id_encoded": f"eai://chunks/chunk/{quote(DEV_CHUNK_ID, safe='')}",
        "unknown_source": "eai://sources/source/nope.md",
        "unknown_doc_type": "eai://sources/type/bogus",
        "unknown_index": "eai://chunks/source/dev-environment.md/9",
        "negative_index": "eai://chunks/source/dev-environment.md/-1",
        "text_index": "eai://chunks/source/dev-environment.md/abc",
        "unknown_chunk_id": "eai://chunks/chunk/no-such-id",
    }.items():
        out[key] = await _read(client, uri)
    return out


def _run(open_client):
    async def go():
        async with open_client() as client:
            return await _collect(client)

    return asyncio.run(asyncio.wait_for(go(), TIMEOUT_SECONDS))


def _wait_for_no_new_servers(before):
    deadline = time.monotonic() + 10
    while real_server_processes() != before and time.monotonic() < deadline:
        time.sleep(0.2)
    assert real_server_processes() == before


@pytest.fixture(scope="module", params=["memory", "stdio", "http"])
def results(request, tmp_path_factory):
    build_fixture_collection()
    before = real_server_processes()
    if request.param == "memory":
        from eai.mcp_server.context import build_context
        from eai.mcp_server.server import create_server

        patch = pytest.MonkeyPatch()
        patch.setenv("EAI_MCP_COLLECTION", COLLECTION)
        try:
            context = build_context()
        finally:
            patch.undo()
        server = create_server(context)
        return _run(lambda: Client(server))
    if request.param == "stdio":
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "eai.mcp_server"],
            env={**os.environ, "PYTHONPATH": str(SRC), "EAI_MCP_COLLECTION": COLLECTION},
        )
        out = _run(lambda: Client(stdio_client(params)))
        _wait_for_no_new_servers(before)
        return out
    with real_http_server(tmp_path_factory.mktemp("mcp_shared_http"), collection=COLLECTION) as (
        _proc,
        port,
        _stderr,
    ):
        out = _run(lambda: Client(f"http://127.0.0.1:{port}/mcp"))
    _wait_for_no_new_servers(before)
    return out


def _rows(result):
    assert not isinstance(result, MCPError), result
    return json.loads(result.contents[0].text)


def test_the_server_offers_search_and_ask_and_reports_its_version(results):
    assert results["tools"] == ["ask", "search"]
    assert results["version"] == "0.2.0"


def test_a_known_answer_query_returns_the_expected_chunk_first(results):
    result = results["search"]

    assert result.is_error is False
    hits = result.structured_content["result"]
    assert len(hits) == 3
    assert hits[0]["source"] == "dev-environment.md"
    assert "redundant" in hits[0]["text"].lower()


def test_the_doc_type_filter_excludes_the_meta_chunk(results):
    hits = results["search"].structured_content["result"]

    assert all(hit["doc_type"] == "primary" for hit in hits)
    assert "process-overview.md" not in [hit["source"] for hit in hits]


def test_hits_come_back_in_raw_distance_order(results):
    distances = [hit["distance"] for hit in results["search"].structured_content["result"]]

    assert distances == sorted(distances)


def test_an_unknown_doc_type_is_a_readable_tool_error(results):
    result = results["bad_doc_type"]

    assert result.is_error is True
    assert "unknown doc_type" in result.content[0].text


def test_k_above_max_results_is_a_readable_tool_error(results):
    result = results["too_many"]

    assert result.is_error is True
    assert "exceeds max_results" in result.content[0].text


def test_the_sources_resource_lists_every_source_as_json(results):
    result = results["sources"]
    rows = _rows(result)

    assert result.contents[0].mime_type == "application/json"
    assert [row["source"] for row in rows] == SOURCE_NAMES
    assert [row["doc_type"] for row in rows] == ["primary"] * 5 + ["meta"]
    assert all(row["chunk_count"] == 1 for row in rows)


def test_the_sources_by_type_resource_lists_only_meta_sources(results):
    assert _rows(results["sources_meta"]) == [
        {"source": "process-overview.md", "doc_type": "meta", "chunk_count": 1}
    ]


def test_the_source_resource_gives_doc_type_and_chunk_count(results):
    assert _rows(results["source_one"]) == {
        "source": "dev-environment.md",
        "doc_type": "primary",
        "chunk_count": 1,
    }


def test_the_chunks_resource_lists_all_six_chunks(results):
    rows = _rows(results["chunks"])

    assert len(rows) == 6
    assert [row["source"] for row in rows] == SOURCE_NAMES
    assert all(row["chunk_index"] == 0 for row in rows)
    assert "Do not create a venv" in rows[2]["text"]


def test_the_chunks_by_type_resource_lists_only_the_meta_chunk(results):
    rows = _rows(results["chunks_meta"])

    assert [row["source"] for row in rows] == ["process-overview.md"]


def test_overlapping_templates_reach_different_handlers(results):
    # eai://chunks/source/{source} returns a list; .../{chunk_index} returns one object.
    as_list = _rows(results["chunks_source"])
    as_one = _rows(results["chunk_index"])

    assert isinstance(as_list, list)
    assert isinstance(as_one, dict)
    assert as_list == [as_one]
    assert [row["source"] for row in as_list] == ["dev-environment.md"]
    assert (as_one["source"], as_one["chunk_index"]) == ("dev-environment.md", 0)
    assert "Do not create a venv" in as_one["text"]


def test_a_chunk_is_found_by_raw_and_by_percent_encoded_id(results):
    raw = _rows(results["chunk_id"])
    encoded = _rows(results["chunk_id_encoded"])

    assert raw["id"] == DEV_CHUNK_ID
    assert "Do not create a venv" in raw["text"]
    assert encoded == raw


@pytest.mark.parametrize(
    "key",
    [
        "unknown_source",
        "unknown_doc_type",
        "unknown_index",
        "negative_index",
        "text_index",
        "unknown_chunk_id",
    ],
)
def test_bad_resource_values_are_invalid_params(results, key):
    assert isinstance(results[key], MCPError), key
    assert results[key].error.code == -32602
