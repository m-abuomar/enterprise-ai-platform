"""The graph's retrieval with a fake direct search and a fake MCP tool: no server."""

import asyncio
import json

import pytest
from agent_framework import Content

from eai.agents import common, retrieval
from eai.chunking.chunk import Chunk
from eai.settings import AgentConfig, AppConfig

HIT = {
    "id": "guide.md:3",
    "source": "guide.md",
    "chunk_index": 3,
    "doc_type": "primary",
    "text": "passage",
    "distance": 0.2,
}


class FakeTool:
    """Stands in for MCPStreamableHTTPTool and records how it was used."""

    def __init__(self, **kwargs):
        self.settings = kwargs
        self.calls = []
        self.closed = False
        FakeTool.made.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *error):
        self.closed = True

    async def call_tool(self, name, **arguments):
        self.calls.append((name, arguments))
        return [Content.from_text(json.dumps({"result": [HIT]}))]


@pytest.fixture
def tools(monkeypatch):
    FakeTool.made = []
    monkeypatch.setattr(retrieval, "MCPStreamableHTTPTool", FakeTool)
    return FakeTool.made


def search(config, *queries, adapter=None):
    async def run():
        async with retrieval.open_retrieve(config, adapter) as retrieve:
            return [await retrieve(query) for query in queries]

    return asyncio.run(run())


def mcp_config(**settings) -> AppConfig:
    return AppConfig.model_validate({"agent": {"retrieval": "mcp"}, "retrieval": settings})


def test_direct_is_the_default_and_opens_no_connection(monkeypatch, tools):
    async def direct(query):
        return [query]

    monkeypatch.setattr(common, "build_retrieve", lambda adapter, config: direct)

    assert search(AppConfig(), "q", adapter="adapter") == [["q"]]
    assert tools == []


def test_the_queries_of_a_run_share_one_connection(tools):
    search(mcp_config(), "first", "second")

    [tool] = tools
    assert [arguments["query"] for _, arguments in tool.calls] == ["first", "second"]
    assert tool.closed


def test_only_the_search_tool_of_the_configured_server_is_used(tools):
    config = mcp_config()
    config.agent.mcp_url = "http://server:1234/mcp"

    search(config, "q")

    assert tools[0].settings["url"] == "http://server:1234/mcp"
    assert tools[0].settings["allowed_tools"] == ["search"]


@pytest.mark.parametrize(("settings", "timeout"), [({}, 120), ({"mcp_timeout": 300}, 300)])
def test_the_request_timeout_comes_from_the_config(tools, settings, timeout):
    config = AppConfig.model_validate({"agent": {"retrieval": "mcp", **settings}})

    search(config, "q")

    assert tools[0].settings["request_timeout"] == timeout


def test_a_timeout_of_zero_is_rejected():
    with pytest.raises(ValueError):
        AgentConfig(mcp_timeout=0)


@pytest.mark.parametrize(("doc_type", "sent"), [("primary", "primary"), (None, "")])
def test_k_and_doc_type_come_from_the_config(tools, doc_type, sent):
    search(mcp_config(top_k=2, doc_type=doc_type), "q")

    assert tools[0].calls == [("search", {"query": "q", "k": 2, "doc_type": sent})]


def test_a_hit_becomes_a_chunk(tools):
    [[chunk]] = search(mcp_config(), "q")

    assert chunk == Chunk.from_stored(
        "guide.md:3", "passage", {"source": "guide.md", "chunk_index": 3, "doc_type": "primary"}
    )
    assert (chunk.source_id, chunk.chunk_index) == ("guide.md", 3)


def test_an_unknown_retrieval_setting_is_rejected():
    with pytest.raises(ValueError):
        AgentConfig(retrieval="other")
