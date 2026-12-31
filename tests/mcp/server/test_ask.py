"""Unit tests for run_ask in eai.mcp.server.tools (Story 2.2.4).

No Chroma, no models, no LLM: a fake adapter and a fake pipeline on the context. Messages and
the doc_type value passed for "whole corpus" are literals on purpose, so a change fails loudly.
"""

from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server import tools
from eai.settings import AppConfig

LLM = object()

RESULT = {
    "answer": "42",
    "sources": ["a.md", "a.md", "b.md"],
    "contexts": ["first", "second", "third"],
    "extra": "not part of the tool result",
}


class FakeAdapter:
    def __init__(self, count=5, count_error=None):
        self._count = count
        self._count_error = count_error
        self.count_calls = 0

    def count(self):
        self.count_calls += 1
        if self._count_error:
            raise self._count_error
        return self._count


class FakePipeline:
    """Stands in for the eai.rag.query module: it only needs answer_question."""

    def __init__(self, result=RESULT, error=None):
        self._result = result
        self._error = error
        self.calls = []

    def answer_question(self, adapter, llm, question, k=None, doc_type=None, config=None):
        self.calls.append(
            {
                "adapter": adapter,
                "llm": llm,
                "question": question,
                "k": k,
                "doc_type": doc_type,
                "config": config,
            }
        )
        if self._error:
            raise self._error
        return self._result


def make_context(adapter=None, pipeline=None):
    config = AppConfig.model_validate({"retrieval": {"top_k": 5}})
    return SimpleNamespace(
        adapter=adapter or FakeAdapter(),
        config=config,
        llm=LLM,
        pipeline=pipeline or FakePipeline(),
    )


def test_ask_returns_answer_sources_and_contexts_only():
    result = tools.run_ask(make_context(), "why?", None, None)

    assert result == {
        "answer": "42",
        "sources": ["a.md", "a.md", "b.md"],
        "contexts": ["first", "second", "third"],
    }


def test_ask_passes_the_context_objects_and_the_question_to_the_pipeline():
    adapter = FakeAdapter()
    pipeline = FakePipeline()
    context = make_context(adapter, pipeline)

    tools.run_ask(context, "why?", None, None)

    assert len(pipeline.calls) == 1
    call = pipeline.calls[0]
    assert call["adapter"] is adapter
    assert call["llm"] is LLM
    assert call["config"] is context.config
    assert call["question"] == "why?"
    assert call["k"] is None


def test_ask_without_doc_type_asks_for_the_whole_corpus_with_an_empty_string():
    pipeline = FakePipeline()

    tools.run_ask(make_context(pipeline=pipeline), "why?", None, None)

    assert pipeline.calls[0]["doc_type"] == ""


def test_ask_with_an_explicit_k_and_doc_type_forwards_them():
    pipeline = FakePipeline()

    tools.run_ask(make_context(pipeline=pipeline), "why?", 3, "meta")

    assert pipeline.calls[0]["k"] == 3
    assert pipeline.calls[0]["doc_type"] == "meta"


def test_ask_with_an_empty_doc_type_asks_for_the_whole_corpus():
    pipeline = FakePipeline()

    tools.run_ask(make_context(pipeline=pipeline), "why?", None, "")

    assert pipeline.calls[0]["doc_type"] == ""


@pytest.mark.parametrize("k", [1, 50])
def test_ask_accepts_k_at_the_ends_of_the_allowed_range(k):
    pipeline = FakePipeline()

    tools.run_ask(make_context(pipeline=pipeline), "why?", k, None)

    assert pipeline.calls[0]["k"] == k


@pytest.mark.parametrize("k", [0, -1, 51])
def test_ask_rejects_k_outside_the_range_before_the_adapter_is_used(k):
    adapter = FakeAdapter()
    pipeline = FakePipeline()

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(adapter, pipeline), "why?", k, None)

    assert f"k must be between 1 and 50, got {k}" in str(info.value)
    assert adapter.count_calls == 0
    assert pipeline.calls == []


@pytest.mark.parametrize("question", ["", "   ", "\n"])
def test_ask_rejects_a_blank_question_before_the_adapter_is_used(question):
    adapter = FakeAdapter()
    pipeline = FakePipeline()

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(adapter, pipeline), question, None, None)

    assert "question must not be empty" in str(info.value)
    assert adapter.count_calls == 0
    assert pipeline.calls == []


@pytest.mark.parametrize("doc_type", ["other", " ", "Primary"])
def test_ask_rejects_an_unknown_doc_type_before_the_adapter_is_used(doc_type):
    adapter = FakeAdapter()
    pipeline = FakePipeline()

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(adapter, pipeline), "why?", None, doc_type)

    assert "unknown doc_type" in str(info.value)
    assert adapter.count_calls == 0
    assert pipeline.calls == []


def test_ask_on_an_empty_collection_is_a_readable_error():
    pipeline = FakePipeline()

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(FakeAdapter(count=0), pipeline), "why?", None, None)

    assert "the collection is empty" in str(info.value)
    assert pipeline.calls == []


def test_ask_on_a_backend_without_count_is_a_readable_error():
    adapter = FakeAdapter(count_error=NotImplementedError())

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(adapter), "why?", None, None)

    assert "this backend does not support the operation" in str(info.value)


def test_ask_failure_in_the_pipeline_names_its_type_and_message():
    pipeline = FakePipeline(error=RuntimeError("boom"))

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(pipeline=pipeline), "why?", None, None)

    assert "RuntimeError: boom" in str(info.value)


def test_ask_value_error_from_the_pipeline_is_readable():
    pipeline = FakePipeline(error=ValueError("retrieval mode 'all' needs the reranker"))

    with pytest.raises(ToolError) as info:
        tools.run_ask(make_context(pipeline=pipeline), "why?", None, None)

    assert "ValueError: retrieval mode 'all' needs the reranker" in str(info.value)


@pytest.mark.parametrize(
    ("answer", "message"),
    [("  \n", "empty answer"), ("dev-environment.md", "only names its sources")],
)
def test_ask_with_an_unusable_answer_is_a_tool_error(answer, message):
    pipeline = FakePipeline(result={**RESULT, "answer": answer})

    with pytest.raises(ToolError, match=message):
        tools.run_ask(make_context(pipeline=pipeline), "why?", None, None)


class FailingSetupContext:
    """A context whose set-up failed: reading config raises, as PendingContext does."""

    @property
    def config(self):
        raise RuntimeError("collection missing")


def test_ask_with_a_failed_setup_is_a_readable_error():
    with pytest.raises(ToolError, match="RuntimeError: collection missing"):
        tools.run_ask(FailingSetupContext(), "a question", None, None)


@pytest.mark.parametrize(
    "question, doc_type, message",
    [(" ", None, "question must not be empty"), ("a question", "all", "unknown doc_type")],
)
def test_ask_checks_the_question_and_doc_type_before_the_setup_is_read(question, doc_type, message):
    with pytest.raises(ToolError, match=message):
        tools.run_ask(FailingSetupContext(), question, None, doc_type)
