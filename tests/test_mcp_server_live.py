"""Live check of the MCP server over stdio (Story 2.2.3).

Builds its own small Chroma collection (never the production one), starts
`python -m eai.mcp_server` as a subprocess pointed at it through EAI_MCP_COLLECTION, and
talks to it with the SDK's stdio client. Needs the Chroma service and the embedding model,
so it runs in CI. If Chroma is unreachable this FAILS instead of skipping: a skipped check
would let a broken CI setup look green. One session serves every check.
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

import eai.registrations  # noqa: F401 - registers embedders and adapters
from eai.chunking.base import Chunk, make_chunk_id
from eai.embeddings.base import get_embedding_provider_from_config
from eai.vector_db.adapters.chroma import ChromaAdapter

pytestmark = pytest.mark.live

SRC = Path(__file__).resolve().parents[1] / "src"
COLLECTION = "mcp_server_live_test"
QUESTION = "Should I create a venv inside the Dev Container?"
TIMEOUT_SECONDS = 300  # a guess: the Lab saw 25 to 37 s to the first reply

# (source, doc_type, text). The meta chunk is the nearest in meaning to the question on
# purpose, so the doc_type filter has something to exclude.
CORPUS = [
    (
        "dev-environment.md",
        "primary",
        "Do not create a venv inside the Dev Container. It is redundant, because the "
        "container already isolates the Python environment.",
    ),
    (
        "ml-fundamentals.md",
        "primary",
        "Supervised learning trains a model on labeled data, while unsupervised learning "
        "finds structure without labels.",
    ),
    (
        "cooking.md",
        "primary",
        "Simmer the tomato sauce for twenty minutes, stirring now and then, before adding "
        "the basil.",
    ),
    (
        "astronomy.md",
        "primary",
        "Jupiter is the largest planet in the solar system and has more than ninety known moons.",
    ),
    (
        "gardening.md",
        "primary",
        "Water tomato seedlings in the morning and keep the soil evenly moist but not soaked.",
    ),
    (
        "process-overview.md",
        "meta",
        "Meta note: whether to create a venv inside the Dev Container was discussed at length "
        "in this process document.",
    ),
]


def build_fixture_collection():
    adapter = ChromaAdapter(get_embedding_provider_from_config(), collection_name=COLLECTION)
    adapter.connect()
    adapter.reset()
    chunks = [
        Chunk(
            id=make_chunk_id(source, text),
            text=text,
            source_id=source,
            chunk_index=0,
            metadata={"doc_type": doc_type},
        )
        for source, doc_type, text in CORPUS
    ]
    adapter.upsert(chunks)
    assert adapter.count() == len(CORPUS)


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
        env={**os.environ, "PYTHONPATH": str(SRC), "EAI_MCP_COLLECTION": COLLECTION},
    )
    out = {}
    async with Client(stdio_client(params)) as client:
        listed = await client.list_tools()
        out["tools"] = [tool.name for tool in listed.tools]
        out["version"] = client.server_info.version
        out["search"] = await client.call_tool(
            "search", {"query": QUESTION, "k": 3, "doc_type": "primary"}
        )
        out["bad_doc_type"] = await client.call_tool(
            "search", {"query": QUESTION, "doc_type": "all"}
        )
        out["too_many"] = await client.call_tool("search", {"query": QUESTION, "k": 51})
    return out


@pytest.fixture(scope="module")
def session():
    build_fixture_collection()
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


def test_the_server_offers_search_and_ask_and_reports_its_version(session):
    assert sorted(session["tools"]) == ["ask", "search"]
    assert session["version"] == "0.2.0"


def test_a_known_answer_query_returns_the_expected_chunk_first(session):
    result = session["search"]

    assert result.is_error is False
    hits = result.structured_content["result"]
    assert len(hits) == 3
    assert hits[0]["source"] == "dev-environment.md"
    assert "redundant" in hits[0]["text"].lower()


def test_the_doc_type_filter_excludes_the_meta_chunk(session):
    hits = session["search"].structured_content["result"]

    assert all(hit["doc_type"] == "primary" for hit in hits)
    assert "process-overview.md" not in [hit["source"] for hit in hits]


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
