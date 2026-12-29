"""Unit tests for eai.mcp.server.tools: flattening, validation, error mapping (2.2.3).

No Chroma, no models, no server: fakes only.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server import tools
from eai.settings import AppConfig
from eai.vector_db.adapters import chroma as chroma_module

RESULT = {
    "ids": [["a.md::1", "b.md::2"]],
    "documents": [["first text", "second text"]],
    "metadatas": [
        [
            {"source": "a.md", "chunk_index": 0, "doc_type": "primary", "strategy": "recursive"},
            {"source": "b.md", "chunk_index": 4, "doc_type": "meta"},
        ]
    ],
    "distances": [[0.25, 0.75]],
}


class FakeAdapter:
    def __init__(self, count=5, result=RESULT, count_error=None):
        self._count = count
        self._result = result
        self._count_error = count_error
        self.queries = []

    def count(self):
        if self._count_error:
            raise self._count_error
        return self._count

    def query(self, query_text, k=3, doc_type=None):
        self.queries.append((query_text, k, doc_type))
        return self._result


def make_context(adapter, top_k=5):
    config = AppConfig.model_validate({"retrieval": {"top_k": top_k}})
    return SimpleNamespace(adapter=adapter, config=config)


# ---- flatten_query_result ----------------------------------------------------------


def test_flatten_gives_one_entry_per_chunk_in_order():
    hits = tools.flatten_query_result(RESULT)

    assert hits == [
        {
            "id": "a.md::1",
            "source": "a.md",
            "chunk_index": 0,
            "doc_type": "primary",
            "text": "first text",
            "distance": 0.25,
        },
        {
            "id": "b.md::2",
            "source": "b.md",
            "chunk_index": 4,
            "doc_type": "meta",
            "text": "second text",
            "distance": 0.75,
        },
    ]


def test_flatten_a_missing_doc_type_becomes_none():
    result = {**RESULT, "metadatas": [[{"source": "a.md", "chunk_index": 0}, None]]}

    hits = tools.flatten_query_result(result)

    assert hits[0]["doc_type"] is None
    assert (hits[1]["source"], hits[1]["chunk_index"], hits[1]["doc_type"]) == ("", 0, None)


def test_flatten_an_empty_result_is_an_empty_list():
    empty = {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    assert tools.flatten_query_result(empty) == []


def test_flatten_lists_of_different_lengths_are_an_error():
    broken = {**RESULT, "distances": [[0.25]]}

    with pytest.raises(ValueError, match="different lengths"):
        tools.flatten_query_result(broken)


# ---- validate_doc_type -------------------------------------------------------------


@pytest.mark.parametrize("value", [None, "primary", "meta"])
def test_valid_doc_types_pass(value):
    tools.validate_doc_type(value)


@pytest.mark.parametrize("value", ["all", "", "Primary"])
def test_other_doc_types_are_a_tool_error(value):
    with pytest.raises(ToolError, match="unknown doc_type"):
        tools.validate_doc_type(value)


# ---- tool_errors -------------------------------------------------------------------


def test_tool_errors_lets_a_tool_error_through_unchanged():
    original = ToolError("already readable")

    with pytest.raises(ToolError) as caught:
        with tools.tool_errors():
            raise original

    assert caught.value is original


def test_tool_errors_maps_not_implemented():
    with pytest.raises(ToolError, match="this backend does not support the operation"):
        with tools.tool_errors():
            raise NotImplementedError


def test_tool_errors_names_the_type_of_any_other_failure():
    with pytest.raises(ToolError, match="RuntimeError: boom"):
        with tools.tool_errors():
            raise RuntimeError("boom")


def test_tool_errors_puts_the_message_on_one_line():
    with pytest.raises(ToolError) as caught:
        with tools.tool_errors():
            raise RuntimeError("first\n  second")

    assert str(caught.value) == "RuntimeError: first second"


# ---- run_search --------------------------------------------------------------------


@pytest.mark.parametrize("query", ["", "   ", "\n\t"])
def test_a_blank_query_is_rejected_before_the_adapter_is_used(query):
    adapter = FakeAdapter()

    with pytest.raises(ToolError, match="query must not be empty"):
        tools.run_search(make_context(adapter), query, None, None)

    assert adapter.queries == []


def test_an_unknown_doc_type_is_rejected_before_the_adapter_is_used():
    adapter = FakeAdapter()

    with pytest.raises(ToolError, match="unknown doc_type"):
        tools.run_search(make_context(adapter), "q", None, "all")

    assert adapter.queries == []


def test_an_empty_collection_is_a_readable_error():
    adapter = FakeAdapter(count=0)

    with pytest.raises(ToolError, match="the collection is empty"):
        tools.run_search(make_context(adapter), "q", None, None)

    assert adapter.queries == []


def test_k_defaults_to_the_configured_top_k():
    adapter = FakeAdapter()

    tools.run_search(make_context(adapter, top_k=7), "my question", None, None)

    assert adapter.queries == [("my question", 7, None)]


def test_search_with_an_empty_doc_type_searches_the_whole_corpus():
    adapter = FakeAdapter()

    tools.run_search(make_context(adapter, top_k=7), "q", None, "")

    assert adapter.queries == [("q", 7, None)]


def test_search_rejects_a_blank_doc_type():
    adapter = FakeAdapter()

    with pytest.raises(ToolError, match="unknown doc_type"):
        tools.run_search(make_context(adapter), "q", None, " ")

    assert adapter.queries == []


def test_none_if_empty_turns_an_empty_doc_type_into_none():
    assert tools.none_if_empty("") is None


@pytest.mark.parametrize("value", [None, "primary", "meta", " ", "all", "Primary"])
def test_none_if_empty_leaves_every_other_doc_type_alone(value):
    assert tools.none_if_empty(value) == value


def test_an_explicit_k_and_doc_type_reach_the_adapter():
    adapter = FakeAdapter()

    hits = tools.run_search(make_context(adapter), "q", 3, "primary")

    assert adapter.queries == [("q", 3, "primary")]
    assert [h["id"] for h in hits] == ["a.md::1", "b.md::2"]


def test_a_backend_without_count_is_a_readable_error():
    adapter = FakeAdapter(count_error=NotImplementedError())

    with pytest.raises(ToolError, match="this backend does not support the operation"):
        tools.run_search(make_context(adapter), "q", None, None)


def test_a_backend_failure_names_its_type_and_message():
    adapter = FakeAdapter(count_error=ConnectionError("chroma is down"))

    with pytest.raises(ToolError, match="ConnectionError: chroma is down"):
        tools.run_search(make_context(adapter), "q", None, None)


def test_k_above_the_adapters_max_results_is_rejected_by_the_adapter_itself():
    embedder = MagicMock()
    adapter = chroma_module.ChromaAdapter(embedder, max_results=10)
    adapter.collection = MagicMock()
    adapter.collection.count.return_value = 5

    with pytest.raises(ToolError, match="k .*11.* exceeds max_results .*10"):
        tools.run_search(make_context(adapter), "q", 11, None)

    embedder.embed.assert_not_called()


def test_k_below_one_is_rejected_by_the_adapter_itself():
    adapter = chroma_module.ChromaAdapter(MagicMock())
    adapter.collection = MagicMock()
    adapter.collection.count.return_value = 5

    with pytest.raises(ToolError, match="k must be at least 1"):
        tools.run_search(make_context(adapter), "q", 0, None)
