"""The MCP server surface through the SDK client: ask and the eight resources (Story 2.2.4).

In-memory client and fakes only: no Chroma, no models, no LLM, no subprocess. The chunk ids
have the real shape (source name, "::", a hash-like suffix), because the id template is the
one most likely to disagree with a colon. Error codes are literals on purpose.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
from mcp import Client, MCPError

from eai.chunking.base import Chunk
from eai.mcp.server import server as server_module
from eai.settings import AppConfig


def make_chunk(chunk_id, source, index, text, doc_type="primary"):
    return Chunk(
        id=chunk_id,
        text=text,
        source_id=source,
        chunk_index=index,
        metadata={"doc_type": doc_type},
    )


CHUNKS = [
    make_chunk("b.md::bb01", "b.md", 1, "beta two"),
    make_chunk("a.md::aa00", "a.md", 0, "alpha"),
    make_chunk("b.md::bb00", "b.md", 0, "beta one"),
    make_chunk("notes.md::nn00", "notes.md", 0, "a note", doc_type="meta"),
]

RESULT = {
    "answer": "42",
    "sources": ["a.md", "a.md", "b.md"],
    "contexts": ["first", "second", "third"],
}


class FakeAdapter:
    def __init__(self, count=4, error=None):
        self._count = count
        self.error = error

    def _fail_if_asked(self):
        if self.error is not None:
            raise self.error

    def count(self):
        return self._count

    def get_all_chunks(self, doc_type=None):
        self._fail_if_asked()
        return [c for c in CHUNKS if doc_type is None or c.metadata["doc_type"] == doc_type]

    def get_all_sources_info(self, doc_type=None):
        self._fail_if_asked()
        grouped = {}
        for c in self.get_all_chunks(doc_type):
            entry = grouped.setdefault(
                c.source_id,
                {"source": c.source_id, "doc_type": c.metadata["doc_type"], "chunk_count": 0},
            )
            entry["chunk_count"] += 1
        return [grouped[name] for name in sorted(grouped)]

    def get_source_info(self, source_id):
        self._fail_if_asked()
        return next((s for s in self.get_all_sources_info() if s["source"] == source_id), None)

    def get_chunks_for_source(self, source_id, chunk_index=None):
        self._fail_if_asked()
        rows = [
            c
            for c in CHUNKS
            if c.source_id == source_id and (chunk_index is None or c.chunk_index == chunk_index)
        ]
        return sorted(rows, key=lambda c: c.chunk_index)

    def get_chunk(self, chunk_id):
        self._fail_if_asked()
        return next((c for c in CHUNKS if c.id == chunk_id), None)


class FakePipeline:
    def __init__(self):
        self.calls = []

    def answer_question(self, adapter, llm, question, k=None, doc_type=None, config=None):
        self.calls.append({"question": question, "k": k, "doc_type": doc_type})
        return RESULT


def make_server(adapter=None, pipeline=None):
    context = SimpleNamespace(
        adapter=adapter or FakeAdapter(),
        config=AppConfig(),
        llm=None,
        pipeline=pipeline or FakePipeline(),
    )
    return server_module.create_server(context)


async def _read(server, uri):
    async with Client(server) as client:
        try:
            return await client.read_resource(uri)
        except MCPError as exc:  # caught inside the client block: outside it, it is wrapped
            return exc


async def _call(server, name, arguments):
    async with Client(server) as client:
        return await client.call_tool(name, arguments)


def read(uri, adapter=None):
    return asyncio.run(asyncio.wait_for(_read(make_server(adapter), uri), 30))


def read_json(uri):
    result = read(uri)
    assert not isinstance(result, MCPError), result
    return json.loads(result.contents[0].text)


def ids(rows):
    return [row["id"] for row in rows]


# ---- the eight resources ------------------------------------------------------------


def test_sources_lists_every_source_sorted_by_name():
    assert read_json("eai://sources") == [
        {"source": "a.md", "doc_type": "primary", "chunk_count": 1},
        {"source": "b.md", "doc_type": "primary", "chunk_count": 2},
        {"source": "notes.md", "doc_type": "meta", "chunk_count": 1},
    ]


def test_sources_by_type_lists_only_that_type():
    assert read_json("eai://sources/type/meta") == [
        {"source": "notes.md", "doc_type": "meta", "chunk_count": 1}
    ]


def test_one_source_gives_doc_type_and_chunk_count():
    assert read_json("eai://sources/source/b.md") == {
        "source": "b.md",
        "doc_type": "primary",
        "chunk_count": 2,
    }


def test_chunks_lists_every_chunk_by_source_then_index():
    assert ids(read_json("eai://chunks")) == [
        "a.md::aa00",
        "b.md::bb00",
        "b.md::bb01",
        "notes.md::nn00",
    ]


def test_chunks_by_type_lists_only_that_type():
    assert ids(read_json("eai://chunks/type/primary")) == [
        "a.md::aa00",
        "b.md::bb00",
        "b.md::bb01",
    ]


def test_chunks_of_one_source_come_in_index_order():
    assert ids(read_json("eai://chunks/source/b.md")) == ["b.md::bb00", "b.md::bb01"]


def test_one_chunk_by_source_and_index():
    row = read_json("eai://chunks/source/b.md/1")

    assert row["id"] == "b.md::bb01"
    assert row["text"] == "beta two"


def test_one_chunk_by_id_with_colons_in_the_uri():
    assert read_json("eai://chunks/chunk/b.md::bb01")["text"] == "beta two"


def test_one_chunk_by_percent_encoded_id():
    assert read_json("eai://chunks/chunk/b.md%3A%3Abb01")["text"] == "beta two"


def test_resources_are_served_as_json():
    result = read("eai://sources")

    assert not isinstance(result, MCPError), result
    assert result.contents[0].mime_type == "application/json"


@pytest.mark.parametrize(
    "uri",
    [
        "eai://sources/source/nope.md",
        "eai://chunks/source/nope.md",
        "eai://chunks/source/b.md/abc",
        "eai://chunks/source/b.md/9",
        "eai://chunks/chunk/nope",
        "eai://sources/type/other",
        "eai://chunks/type/other",
    ],
)
def test_a_wrong_argument_reaches_the_client_as_invalid_params(uri):
    result = read(uri)

    assert isinstance(result, MCPError), result
    assert result.error.code == -32602


def test_a_failing_backend_reaches_the_client_as_an_internal_error_with_the_reason():
    result = read("eai://chunks", FakeAdapter(error=NotImplementedError()))

    assert isinstance(result, MCPError), result
    assert result.error.code == -32603
    assert "this backend does not support the operation" in result.error.message


# ---- the ask tool -------------------------------------------------------------------


def test_ask_returns_the_answer_sources_and_contexts():
    result = asyncio.run(asyncio.wait_for(_call(make_server(), "ask", {"question": "why?"}), 30))

    assert result.is_error is False
    assert result.structured_content["answer"] == "42"
    assert result.structured_content["sources"] == ["a.md", "a.md", "b.md"]
    assert result.structured_content["contexts"] == ["first", "second", "third"]


def test_ask_forwards_k_and_doc_type_to_the_pipeline():
    pipeline = FakePipeline()
    arguments = {"question": "why?", "k": 2, "doc_type": "meta"}

    asyncio.run(asyncio.wait_for(_call(make_server(pipeline=pipeline), "ask", arguments), 30))

    assert pipeline.calls == [{"question": "why?", "k": 2, "doc_type": "meta"}]


def test_ask_on_an_empty_collection_is_a_readable_error_result():
    server = make_server(adapter=FakeAdapter(count=0))

    result = asyncio.run(asyncio.wait_for(_call(server, "ask", {"question": "why?"}), 30))

    assert result.is_error is True
    assert "the collection is empty" in result.content[0].text


def test_ask_with_k_above_max_results_is_a_readable_error_result():
    arguments = {"question": "why?", "k": 51}

    result = asyncio.run(asyncio.wait_for(_call(make_server(), "ask", arguments), 30))

    assert result.is_error is True
    assert "k must be between 1 and 50, got 51" in result.content[0].text
