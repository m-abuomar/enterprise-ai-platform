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


# ---- run_search with rerank --------------------------------------------------------


def reversing_context(adapter, top_k=5):
    """A context whose reranker reverses the candidates and records its call."""
    context = make_context(adapter, top_k=top_k)
    context.calls = []

    def rerank(query, chunks, model_name, top_n):
        context.calls.append((query, model_name, top_n))
        return chunks[::-1][:top_n]

    context.pipeline = SimpleNamespace(rerank=rerank)
    return context


def test_search_with_rerank_reorders_a_wider_set_of_candidates():
    adapter = FakeAdapter()
    context = reversing_context(adapter, top_k=1)

    hits = tools.run_search(context, "q", None, "primary", rerank=True)

    assert adapter.queries == [("q", context.config.hybrid_search.candidate_depth, "primary")]
    assert context.calls == [("q", context.config.reranker.model_name, 1)]
    assert hits == tools.flatten_query_result(RESULT)[::-1][:1]


def test_search_with_rerank_and_no_candidates_does_not_load_the_reranker():
    empty = {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
    context = reversing_context(FakeAdapter(result=empty))

    assert tools.run_search(context, "q", None, "meta", rerank=True) == []
    assert context.calls == []


@pytest.mark.parametrize("k", [0, 51])
def test_search_with_rerank_leaves_a_bad_k_to_the_adapter(k):
    adapter = FakeAdapter()

    tools.run_search(reversing_context(adapter), "q", k, None, rerank=True)

    assert adapter.queries == [("q", k, None)]


@pytest.mark.parametrize("enabled", [True, False])
def test_search_without_rerank_follows_the_reranker_setting(enabled):
    context = reversing_context(FakeAdapter())
    context.config.reranker.enabled = enabled

    tools.run_search(context, "q", None, None)

    assert bool(context.calls) is enabled
