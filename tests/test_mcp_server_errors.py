"""Error cases for the real MCP server that need the real pipeline or a real process (2.2.5).

Invalid mode: retrieval mode 'all' with the reranker off raises ValueError inside
answer_question. No transport can set that config, so the case runs in memory with the real
rag_pipeline and a fake adapter. LLM unreachable: the real server is started over stdio with
OLLAMA_HOST pointing at a closed port, so the Ollama call fails with ConnectionError. Neither
case needs Ollama, so both run in CI. The ask success path (2.3.4) runs through the
consumer: over stdio once with a stub on OLLAMA_HOST (runs in CI) and once with the real
model (skipped where Ollama or its model is missing), and over streamable HTTP to a server
the test starts, with the stub (runs in CI).
"""

import asyncio
import os
import sys
import time
from types import SimpleNamespace

import ollama
import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from eai.mcp.client.stdio import ask_through_server
from eai.mcp.client.streamable_http import ask_through_streamable_http
from tests.mcp_server_fixture import (
    COLLECTION,
    QUESTION,
    build_fixture_collection,
    fixture_server_params,
)
from tests.mcp_test_helpers import TIMEOUT_SECONDS, real_http_server, real_server_processes
from tests.ollama_stub import STUB_ANSWER, ollama_stub
from tests.paths import SRC

pytestmark = pytest.mark.live

CLOSED_PORT_HOST = "http://127.0.0.1:1"


# Estimates, not documented limits: whole `make mcp-ask` runs on the fixture collection took
# 124 s and 232.67 s (single runs) and one pytest run passed 300 s. The inner limit plus the
# 150 s start limit stays below the outer one, so a slow model gives the consumer's readable
# timeout message and not a bare TimeoutError.
REAL_MODEL_ASK_TIMEOUT = 420.0
REAL_MODEL_TEST_TIMEOUT = 600

PRIMARY_SOURCES = {
    "dev-environment.md",
    "ml-fundamentals.md",
    "cooking.md",
    "astronomy.md",
    "gardening.md",
}


def require_ollama_model():
    """Skip unless Ollama is reachable and has the model the server will use.

    Asks Ollama for its model list, which loads no model. Only a refused connection or a
    missing model skips; any other failure is left to fail the test.
    """
    from eai.settings import AppConfig

    llm = AppConfig.load().llm
    if llm.provider != "ollama":
        pytest.skip(f"the configured LLM provider is {llm.provider!r}, not Ollama")
    try:
        listed = ollama.Client().list()
    except ConnectionError:
        pytest.skip("Ollama not reachable: skipping the real-model ask test")
    model = llm.model_name
    names = [item.model for item in listed.models]
    if not any(name == model or name.startswith(model + ":") for name in names):
        pytest.skip(f"Ollama has no model {model!r} pulled")


def assert_fixture_result(result, k):
    """What cannot depend on model wording: k contexts and sources, all from primary files."""
    assert len(result.contexts) == k
    assert len(result.sources) == k
    assert set(result.sources) <= PRIMARY_SOURCES


def assert_no_leftover_server(before):
    deadline = time.time() + 10
    while real_server_processes() != before and time.time() < deadline:
        time.sleep(0.2)
    assert real_server_processes() == before


def test_mode_all_without_the_reranker_is_a_readable_tool_error():
    import eai.registrations  # noqa: F401
    from eai import rag_pipeline
    from eai.mcp.server.context import ServerContext
    from eai.mcp.server.server import create_server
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
        args=["-m", "eai.mcp.server"],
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


def test_ask_over_stdio_returns_the_stub_answer_with_sources_and_contexts():
    """The success path of ask over a real stdio server, through the consumer (2.3.4).

    A stub on OLLAMA_HOST stands in for the model, so this runs without Ollama (CI included).
    Nothing asserted depends on model wording: the answer is the stub's fixed text.
    """
    build_fixture_collection()
    before = real_server_processes()

    async def go(url):
        return await ask_through_server(
            QUESTION, k=2, doc_type="primary", params=fixture_server_params(url)
        )

    with ollama_stub() as (url, requests):
        result = asyncio.run(asyncio.wait_for(go(url), TIMEOUT_SECONDS))

    assert result.answer == STUB_ANSWER
    assert_fixture_result(result, 2)
    assert [path for path, _body in requests] == ["/api/chat"]
    assert_no_leftover_server(before)


def test_ask_over_http_returns_the_stub_answer_with_sources_and_contexts(tmp_path, monkeypatch):
    """The same check as the stdio stub test, over streamable HTTP (2.3.4).

    The test starts the real server on a free port with OLLAMA_HOST pointing at the stub
    (real_http_server copies os.environ when it starts), then asks through the URL consumer.
    The port published on the host cannot be reached from here: that stays a manual check.
    """
    build_fixture_collection()
    before = real_server_processes()

    async def go(port):
        return await ask_through_streamable_http(
            QUESTION, f"http://127.0.0.1:{port}/mcp", k=2, doc_type="primary"
        )

    with ollama_stub() as (url, requests):
        monkeypatch.setenv("OLLAMA_HOST", url)
        with real_http_server(tmp_path, collection=COLLECTION) as (_proc, port, _stderr):
            result = asyncio.run(asyncio.wait_for(go(port), TIMEOUT_SECONDS))

    assert result.answer == STUB_ANSWER
    assert_fixture_result(result, 2)
    assert [path for path, _body in requests] == ["/api/chat"]
    assert_no_leftover_server(before)


def test_ask_over_stdio_with_the_real_model_returns_an_answer_with_sources_and_contexts():
    """The same path as the stub test, with the real model (2.3.4). Skipped without Ollama.

    The answer text is not asserted, because it depends on model wording.
    """
    require_ollama_model()
    build_fixture_collection()
    before = real_server_processes()

    async def go():
        return await ask_through_server(
            QUESTION,
            k=2,
            doc_type="primary",
            params=fixture_server_params(),
            ask_timeout=REAL_MODEL_ASK_TIMEOUT,
        )

    result = asyncio.run(asyncio.wait_for(go(), REAL_MODEL_TEST_TIMEOUT))

    assert result.answer.strip()
    assert_fixture_result(result, 2)
    assert_no_leftover_server(before)
