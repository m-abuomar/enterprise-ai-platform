"""Error cases for the real MCP server that need the real pipeline or a real process (2.2.5).

Invalid mode: retrieval mode 'all' with the reranker off raises ValueError inside
answer_question. No transport can set that config, so the case runs in memory with the real
rag_pipeline and a fake adapter. LLM unreachable: the real server is started over stdio with
OLLAMA_HOST pointing at a closed port, so the Ollama call fails with ConnectionError. Neither
case needs Ollama, so both run in CI.
"""

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.mcp_server_fixture import COLLECTION, QUESTION, build_fixture_collection
from tests.mcp_test_helpers import real_server_processes

pytestmark = pytest.mark.live

SRC = Path(__file__).resolve().parents[1] / "src"
CLOSED_PORT_HOST = "http://127.0.0.1:1"
TIMEOUT_SECONDS = 300  # a guess: one real server start is 30 to 50 s


def test_mode_all_without_the_reranker_is_a_readable_tool_error():
    import eai.registrations  # noqa: F401
    from eai import rag_pipeline
    from eai.mcp_server.context import ServerContext
    from eai.mcp_server.server import create_server
    from eai.settings import AppConfig, RetrievalMode

    config = AppConfig.load()
    bad = config.model_copy(
        update={
            "retrieval": config.retrieval.model_copy(update={"mode": RetrievalMode.ALL}),
            "reranker": config.reranker.model_copy(update={"enabled": False}),
        }
    )
    context = ServerContext(
        config=bad,
        adapter=SimpleNamespace(count=lambda: 5),
        llm=SimpleNamespace(),
        pipeline=rag_pipeline,
    )
    server = create_server(context)

    async def go():
        async with Client(server) as client:
            return await client.call_tool("ask", {"question": QUESTION})

    result = asyncio.run(asyncio.wait_for(go(), 120))

    assert result.is_error is True
    assert "ValueError: retrieval mode 'all'" in result.content[0].text


def test_an_unreachable_llm_is_a_readable_error_and_the_server_keeps_answering():
    build_fixture_collection()
    before = real_server_processes()
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp_server"],
        env={
            **os.environ,
            "PYTHONPATH": str(SRC),
            "EAI_MCP_COLLECTION": COLLECTION,
            "OLLAMA_HOST": CLOSED_PORT_HOST,
        },
    )

    async def go():
        async with Client(stdio_client(params)) as client:
            asked = await client.call_tool("ask", {"question": QUESTION, "doc_type": "primary"})
            searched = await client.call_tool(
                "search", {"query": QUESTION, "k": 2, "doc_type": "primary"}
            )
            return asked, searched

    asked, searched = asyncio.run(asyncio.wait_for(go(), TIMEOUT_SECONDS))

    assert asked.is_error is True
    assert "ConnectionError: Failed to connect to Ollama" in asked.content[0].text
    assert searched.is_error is False
    assert real_server_processes() == before
