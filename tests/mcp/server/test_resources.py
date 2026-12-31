"""Tests for the resource logic of the MCP server (Story 2.2.4).

Plain functions over a fake adapter: no SDK client, no Chroma, no model. Error codes and
messages are literals on purpose, so a change to them fails loudly.
"""

import json
from types import SimpleNamespace

import pytest
from mcp import MCPError
from mcp.server.mcpserver.exceptions import ResourceError

from eai.chunking.chunk import Chunk
from eai.mcp.server import resources


def make_chunk(source, index, text="t", doc_type="primary"):
    metadata = {} if doc_type is None else {"doc_type": doc_type}
    return Chunk(
        id=f"{source}::{index}",
        text=text,
        source_id=source,
        chunk_index=index,
        metadata=metadata,
    )


class FakeAdapter:
    def __init__(self, chunks=(), error=None):
        self.chunks = list(chunks)
        self.error = error
        self.calls = []

    def _fail_if_asked(self):
        if self.error is not None:
            raise self.error

    def get_all_chunks(self, doc_type=None):
        self.calls.append(("get_all_chunks", doc_type))
        self._fail_if_asked()
        return [
            c for c in self.chunks if doc_type is None or c.metadata.get("doc_type") == doc_type
        ]

    def get_all_sources_info(self, doc_type=None):
        self.calls.append(("get_all_sources_info", doc_type))
        self._fail_if_asked()
        grouped = {}
        for c in self.chunks:
            if doc_type is not None and c.metadata.get("doc_type") != doc_type:
                continue
            entry = grouped.setdefault(
                c.source_id,
                {"source": c.source_id, "doc_type": c.metadata.get("doc_type"), "chunk_count": 0},
            )
            entry["chunk_count"] += 1
        return [grouped[name] for name in sorted(grouped)]

    def get_chunks_for_source(self, source_id, chunk_index=None):
        self.calls.append(("get_chunks_for_source", source_id, chunk_index))
        self._fail_if_asked()
        rows = [
            c
            for c in self.chunks
            if c.source_id == source_id and (chunk_index is None or c.chunk_index == chunk_index)
        ]
        return sorted(rows, key=lambda c: c.chunk_index)

    def get_chunk(self, chunk_id):
        self.calls.append(("get_chunk", chunk_id))
        self._fail_if_asked()
        return next((c for c in self.chunks if c.id == chunk_id), None)

    def get_source_info(self, source_id):
        self.calls.append(("get_source_info", source_id))
        self._fail_if_asked()
        rows = [c for c in self.chunks if c.source_id == source_id]
        if not rows:
            return None
        return {
            "source": source_id,
            "doc_type": rows[0].metadata.get("doc_type"),
            "chunk_count": len(rows),
        }


CHUNKS = [
    make_chunk("b.md", 1, text="Zoë"),
    make_chunk("a.md", 0, text="alpha"),
    make_chunk("b.md", 0, text="beta"),
    make_chunk("notes.md", 0, text="note", doc_type="meta"),
]


def ctx(adapter):
    return SimpleNamespace(adapter=adapter)


def assert_invalid_params(info, fragment):
    assert info.value.error.code == -32602
    assert fragment in info.value.error.message


def test_chunk_to_dict_has_the_documented_keys():
    row = resources.chunk_to_dict(make_chunk("a.md", 3, text="hello", doc_type="meta"))

    assert row == {
        "id": "a.md::3",
        "source": "a.md",
        "chunk_index": 3,
        "doc_type": "meta",
        "text": "hello",
    }


def test_chunk_to_dict_without_doc_type_metadata_gives_none():
    assert resources.chunk_to_dict(make_chunk("a.md", 0, doc_type=None))["doc_type"] is None


def test_list_sources_all_asks_the_adapter_for_every_source():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.list_sources(ctx(adapter)))

    assert adapter.calls == [("get_all_sources_info", None)]
    assert [entry["source"] for entry in result] == ["a.md", "b.md", "notes.md"]
    assert result[1] == {"source": "b.md", "doc_type": "primary", "chunk_count": 2}


def test_list_sources_by_type_passes_the_doc_type_through():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.list_sources(ctx(adapter), "meta"))

    assert adapter.calls == [("get_all_sources_info", "meta")]
    assert result == [{"source": "notes.md", "doc_type": "meta", "chunk_count": 1}]


@pytest.mark.parametrize("function", [resources.list_sources, resources.list_chunks])
@pytest.mark.parametrize("bad", ["other", "", "Primary"])
def test_unknown_doc_type_is_invalid_params_and_the_adapter_is_not_called(function, bad):
    adapter = FakeAdapter(CHUNKS)

    with pytest.raises(MCPError) as info:
        function(ctx(adapter), bad)

    assert_invalid_params(info, "unknown doc_type")
    assert adapter.calls == []


def test_get_source_returns_doc_type_and_chunk_count():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.get_source_info(ctx(adapter), "b.md"))

    assert adapter.calls == [("get_source_info", "b.md")]
    assert result == {"source": "b.md", "doc_type": "primary", "chunk_count": 2}


def test_get_source_unknown_source_is_invalid_params():
    with pytest.raises(MCPError) as info:
        resources.get_source_info(ctx(FakeAdapter(CHUNKS)), "nope.md")

    assert_invalid_params(info, "unknown source 'nope.md'")


def test_list_chunks_orders_by_source_then_chunk_index():
    result = json.loads(resources.list_chunks(ctx(FakeAdapter(CHUNKS))))

    assert [row["id"] for row in result] == ["a.md::0", "b.md::0", "b.md::1", "notes.md::0"]


def test_list_chunks_by_type_filters_through_the_adapter():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.list_chunks(ctx(adapter), "meta"))

    assert adapter.calls == [("get_all_chunks", "meta")]
    assert [row["id"] for row in result] == ["notes.md::0"]


def test_json_keeps_non_ascii_text_readable():
    text = resources.list_chunks(ctx(FakeAdapter(CHUNKS)))

    assert "Zoë" in text
    assert "\\u00eb" not in text


def test_get_source_chunks_returns_the_chunks_in_index_order():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.get_source_chunks(ctx(adapter), "b.md"))

    assert adapter.calls == [("get_chunks_for_source", "b.md", None)]
    assert [row["chunk_index"] for row in result] == [0, 1]
    assert result[0]["text"] == "beta"


def test_get_source_chunks_unknown_source_is_invalid_params():
    with pytest.raises(MCPError) as info:
        resources.get_source_chunks(ctx(FakeAdapter(CHUNKS)), "nope.md")

    assert_invalid_params(info, "unknown source 'nope.md'")


def test_get_chunk_at_parses_the_index_and_returns_one_chunk():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.get_chunk_at(ctx(adapter), "b.md", "1"))

    assert adapter.calls == [("get_chunks_for_source", "b.md", 1)]
    assert result["id"] == "b.md::1"
    assert result["text"] == "Zoë"


def test_get_chunk_at_index_zero_is_a_valid_index():
    result = json.loads(resources.get_chunk_at(ctx(FakeAdapter(CHUNKS)), "b.md", "0"))

    assert result["id"] == "b.md::0"


@pytest.mark.parametrize("bad", ["abc", "-1", "1.5", "", " 1", "+1"])
def test_get_chunk_at_bad_index_is_invalid_params_and_the_adapter_is_not_called(bad):
    adapter = FakeAdapter(CHUNKS)

    with pytest.raises(MCPError) as info:
        resources.get_chunk_at(ctx(adapter), "b.md", bad)

    assert_invalid_params(info, "chunk_index must be a non-negative integer")
    assert adapter.calls == []


def test_get_chunk_at_missing_chunk_is_invalid_params():
    with pytest.raises(MCPError) as info:
        resources.get_chunk_at(ctx(FakeAdapter(CHUNKS)), "b.md", "7")

    assert_invalid_params(info, "no chunk 7 in source 'b.md'")


def test_get_chunk_by_id_returns_the_chunk():
    adapter = FakeAdapter(CHUNKS)

    result = json.loads(resources.get_chunk_by_id(ctx(adapter), "a.md::0"))

    assert adapter.calls == [("get_chunk", "a.md::0")]
    assert result["text"] == "alpha"


def test_get_chunk_by_id_unknown_id_is_invalid_params():
    with pytest.raises(MCPError) as info:
        resources.get_chunk_by_id(ctx(FakeAdapter(CHUNKS)), "nope")

    assert_invalid_params(info, "unknown chunk id 'nope'")


ALL_RESOURCE_CALLS = [
    lambda c: resources.list_sources(c),
    lambda c: resources.list_sources(c, "primary"),
    lambda c: resources.get_source_info(c, "a.md"),
    lambda c: resources.list_chunks(c),
    lambda c: resources.list_chunks(c, "primary"),
    lambda c: resources.get_source_chunks(c, "a.md"),
    lambda c: resources.get_chunk_at(c, "a.md", "0"),
    lambda c: resources.get_chunk_by_id(c, "a.md::0"),
]


@pytest.mark.parametrize("call", ALL_RESOURCE_CALLS, ids=range(len(ALL_RESOURCE_CALLS)))
def test_backend_without_the_operation_becomes_a_readable_resource_error(call):
    adapter = FakeAdapter(CHUNKS, error=NotImplementedError())

    with pytest.raises(ResourceError) as info:
        call(ctx(adapter))

    assert "this backend does not support the operation" in str(info.value)


@pytest.mark.parametrize("call", ALL_RESOURCE_CALLS, ids=range(len(ALL_RESOURCE_CALLS)))
def test_other_backend_failures_name_the_type_and_message(call):
    adapter = FakeAdapter(CHUNKS, error=RuntimeError("boom"))

    with pytest.raises(ResourceError) as info:
        call(ctx(adapter))

    assert "RuntimeError: boom" in str(info.value)


def test_a_backend_message_is_put_on_one_line():
    with pytest.raises(ResourceError) as info:
        with resources.resource_errors():
            raise RuntimeError("first\n  second")

    assert str(info.value) == "RuntimeError: first second"


def test_an_mcp_error_from_the_backend_is_not_wrapped():
    adapter = FakeAdapter(CHUNKS, error=MCPError(code=-32602, message="from below"))

    with pytest.raises(MCPError) as info:
        resources.get_source_info(ctx(adapter), "a.md")

    assert_invalid_params(info, "from below")
