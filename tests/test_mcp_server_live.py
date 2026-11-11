"""Live check of the MCP server over stdio against the real index (Story 2.2.3).

Starts `python -m eai.mcp_server` as a subprocess through the SDK's stdio client, so it
needs the Chroma service and the embedding model (minutes of start-up are not expected,
but the Lab saw 25 to 37 s). One session serves every check. The server only reads the
production collection; the session guard in conftest watches capstone_docs.
"""

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

pytestmark = pytest.mark.live

SRC = Path(__file__).resolve().parents[1] / "src"
QUESTION = "Should I create a venv inside the Dev Container?"
TIMEOUT_SECONDS = 300  # a guess: the Lab saw 25 to 37 s to the first reply


def server_processes():
    """(pid, command line) of every process started with `-m eai.mcp_server`."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                cmdline = f.read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if "-m eai.mcp_server" in cmdline:
            found.append((int(entry), cmdline.strip()))
    return found


async def _session():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp_server"],
        env={**os.environ, "PYTHONPATH": str(SRC)},
    )
    out = {}
    async with Client(stdio_client(params)) as client:
        listed = await client.list_tools()
        out["tools"] = [tool.name for tool in listed.tools]
        out["version"] = client.server_info.version
        out["search"] = await client.call_tool(
            "search", {"query": QUESTION, "k": 10, "doc_type": "primary"}
        )
        out["bad_doc_type"] = await client.call_tool(
            "search", {"query": QUESTION, "doc_type": "all"}
        )
        out["too_many"] = await client.call_tool("search", {"query": QUESTION, "k": 51})
    return out


@pytest.fixture(scope="module")
def session():
    return asyncio.run(asyncio.wait_for(_session(), timeout=TIMEOUT_SECONDS))


def test_the_process_scan_can_find_a_server_command_line():
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "-m", "eai.mcp_server"]
    )
    try:
        time.sleep(0.5)
        assert proc.pid in [pid for pid, _ in server_processes()]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_the_server_offers_search_and_reports_its_version(session):
    assert session["tools"] == ["search"]
    assert session["version"] == "0.1.0"


def test_a_known_answer_query_returns_the_expected_chunk(session):
    result = session["search"]

    assert result.is_error is False
    hits = result.structured_content["result"]
    assert len(hits) == 10
    assert all(hit["doc_type"] == "primary" for hit in hits)
    assert any(
        hit["source"] == "dev-environment.md" and "redundant" in hit["text"].lower() for hit in hits
    )


def test_hits_come_back_in_raw_distance_order(session):
    distances = [hit["distance"] for hit in session["search"].structured_content["result"]]

    assert distances == sorted(distances)


def test_an_unknown_doc_type_is_a_readable_error(session):
    result = session["bad_doc_type"]

    assert result.is_error is True
    assert "unknown doc_type" in result.content[0].text


def test_k_above_max_results_is_a_readable_error(session):
    result = session["too_many"]

    assert result.is_error is True
    assert "exceeds max_results" in result.content[0].text


def test_no_server_process_is_left_after_the_client_exits(session):
    deadline = time.monotonic() + 10
    while server_processes() and time.monotonic() < deadline:
        time.sleep(0.2)

    assert server_processes() == []
