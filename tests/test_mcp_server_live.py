"""Live check of the MCP server over stdio (Story 2.2.3).

Builds its own small Chroma collection (never the production one), starts
`python -m eai.mcp_server` as a subprocess pointed at it through EAI_MCP_COLLECTION, and
talks to it with the SDK's stdio client. Needs the Chroma service and the embedding model,
so it runs in CI. If Chroma is unreachable this FAILS instead of skipping: a skipped check
would let a broken CI setup look green. One session serves every check.
"""

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import Client, MCPError, StdioServerParameters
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


DEV_CHUNK_ID = make_chunk_id("dev-environment.md", CORPUS[0][2])


async def _read(client, uri):
    """The read result, or the MCPError it raised. Caught here: outside the client block it
    would arrive wrapped in an exception group."""
    try:
        return await client.read_resource(uri)
    except MCPError as exc:
        return exc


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
        out["sources"] = await _read(client, "eai://sources")
        out["sources_meta"] = await _read(client, "eai://sources/type/meta")
        out["source_one"] = await _read(client, "eai://sources/source/dev-environment.md")
        out["chunks"] = await _read(client, "eai://chunks")
        out["chunks_meta"] = await _read(client, "eai://chunks/type/meta")
        out["chunks_source"] = await _read(client, "eai://chunks/source/dev-environment.md")
        out["chunk_index"] = await _read(client, "eai://chunks/source/dev-environment.md/0")
        out["chunk_id"] = await _read(client, f"eai://chunks/chunk/{DEV_CHUNK_ID}")
        out["unknown_source"] = await _read(client, "eai://sources/source/nope.md")
        out["unknown_index"] = await _read(client, "eai://chunks/source/dev-environment.md/9")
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


# ---- the resources, on real Chroma (2.2.4) ------------------------------------------

SOURCE_NAMES = [
    "astronomy.md",
    "cooking.md",
    "dev-environment.md",
    "gardening.md",
    "ml-fundamentals.md",
    "process-overview.md",
]


def _rows(result):
    assert not isinstance(result, MCPError), result
    return json.loads(result.contents[0].text)


def test_the_sources_resource_lists_every_source_by_name(session):
    rows = _rows(session["sources"])

    assert [row["source"] for row in rows] == SOURCE_NAMES
    assert all(row["chunk_count"] == 1 for row in rows)
    assert [row["doc_type"] for row in rows] == ["primary"] * 5 + ["meta"]


def test_the_sources_by_type_resource_lists_only_meta_sources(session):
    assert _rows(session["sources_meta"]) == [
        {"source": "process-overview.md", "doc_type": "meta", "chunk_count": 1}
    ]


def test_the_source_resource_gives_doc_type_and_chunk_count(session):
    assert _rows(session["source_one"]) == {
        "source": "dev-environment.md",
        "doc_type": "primary",
        "chunk_count": 1,
    }


def test_the_chunks_resource_lists_every_chunk_ordered_by_source(session):
    rows = _rows(session["chunks"])

    assert [row["source"] for row in rows] == SOURCE_NAMES
    assert all(row["chunk_index"] == 0 for row in rows)
    assert "Do not create a venv" in rows[2]["text"]


def test_the_chunks_by_type_resource_lists_only_the_meta_chunk(session):
    rows = _rows(session["chunks_meta"])

    assert [row["source"] for row in rows] == ["process-overview.md"]
    assert rows[0]["doc_type"] == "meta"


def test_the_chunks_of_one_source_resource_returns_that_sources_chunk(session):
    rows = _rows(session["chunks_source"])

    assert [row["source"] for row in rows] == ["dev-environment.md"]
    assert "Do not create a venv" in rows[0]["text"]


def test_the_chunk_by_index_resource_returns_one_chunk(session):
    row = _rows(session["chunk_index"])

    assert (row["source"], row["chunk_index"]) == ("dev-environment.md", 0)
    assert "Do not create a venv" in row["text"]


def test_the_chunk_by_id_resource_returns_the_chunk_with_that_id(session):
    row = _rows(session["chunk_id"])

    assert row["id"] == DEV_CHUNK_ID
    assert "Do not create a venv" in row["text"]


def test_a_wrong_source_or_index_is_invalid_params_over_stdio(session):
    for key in ("unknown_source", "unknown_index"):
        assert isinstance(session[key], MCPError), key
        assert session[key].error.code == -32602
