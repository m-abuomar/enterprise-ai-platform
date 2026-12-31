"""Tests for src/eai/rag/query.py: answer_question() and _resolve_candidates()."""

from unittest.mock import MagicMock

import pytest

import eai.rag.query as query_module
from eai.chunking.chunk import Chunk
from eai.llm.base import LLMProvider
from eai.settings import AppConfig, LLMConfig, PromptConfig, RetrievalMode


def test_answer_question_uses_config_defaults_when_not_passed(monkeypatch):
    fake_config = MagicMock()
    fake_config.retrieval.top_k = 5
    fake_config.retrieval.doc_type = "primary"
    fake_config.retrieval.mode = "vector"
    fake_config.reranker.enabled = False
    monkeypatch.setattr(query_module.AppConfig, "load", MagicMock(return_value=fake_config))

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {
        "documents": [["some chunk text"]],
        "metadatas": [[{"source": "oci-compute.md", "doc_type": "primary"}]],
        "ids": [["oci-compute.md::1"]],
    }
    fake_llm_provider = MagicMock()
    fake_llm_provider.answer_from_context.return_value = "the answer"

    result = query_module.answer_question(fake_adapter, fake_llm_provider, "a question?")

    fake_adapter.query.assert_called_once_with("a question?", k=5, doc_type="primary")
    assert result["answer"] == "the answer"
    assert result["sources"] == ["oci-compute.md"]
    assert len(result["contexts"]) == len(result["sources"])


def test_answer_question_explicit_args_override_config(monkeypatch):
    from_config_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(query_module.AppConfig, "load", from_config_spy)

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {
        "documents": [["chunk"]],
        "metadatas": [[{"source": "x.md", "doc_type": "meta"}]],
        "ids": [["x.md::1"]],
    }
    fake_llm_provider = MagicMock()
    fake_llm_provider.answer_from_context.return_value = "answer"

    query_module.answer_question(
        fake_adapter, fake_llm_provider, "q?", k=3, doc_type="meta", mode="vector"
    )

    fake_adapter.query.assert_called_once_with("q?", k=3, doc_type="meta")


def test_resolve_candidates_vector_mode_calls_adapter_query():
    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {
        "ids": [["a"]],
        "documents": [["text a"]],
        "metadatas": [[{"source": "x.md"}]],
    }
    candidates = query_module._resolve_candidates(
        fake_adapter, "q", query_module.RetrievalMode.VECTOR, "primary", 5, False, 50, 60
    )
    assert len(candidates) == 1
    assert candidates[0].text == "text a"
    fake_adapter.query.assert_called_once_with("q", k=5, doc_type="primary")


def test_resolve_candidates_keyword_mode_uses_get_all_chunks():
    fake_adapter = MagicMock()
    chunk_a = Chunk(id="a", text="relevant text", source_id="x.md", chunk_index=0, metadata={})
    fake_adapter.get_all_chunks.return_value = [chunk_a]
    candidates = query_module._resolve_candidates(
        fake_adapter, "relevant", query_module.RetrievalMode.KEYWORD, "primary", 5, False, 50, 60
    )
    assert candidates == [chunk_a]
    fake_adapter.get_all_chunks.assert_called_once_with(doc_type="primary")


def test_resolve_candidates_all_mode_returns_every_chunk_unscored():
    fake_adapter = MagicMock()
    chunks = [
        Chunk(id=str(i), text=f"t{i}", source_id="x.md", chunk_index=0, metadata={})
        for i in range(3)
    ]
    fake_adapter.get_all_chunks.return_value = chunks
    candidates = query_module._resolve_candidates(
        fake_adapter, "q", query_module.RetrievalMode.ALL, None, 5, True, 50, 60
    )
    assert len(candidates) == 3


def test_answer_question_mode_all_without_reranker_raises():
    fake_adapter = MagicMock()
    fake_adapter.get_all_chunks.return_value = []
    with pytest.raises(ValueError, match="relies on the reranker"):
        query_module.answer_question(
            fake_adapter, MagicMock(), "q", k=3, doc_type=None, mode="all", use_reranker=False
        )


class FakeLLM(LLMProvider):
    def generate(self, prompt):
        return "an answer"


def make_chunk(text, source, index):
    return Chunk(
        id=f"{source}::{index}", text=text, source_id=source, chunk_index=index, metadata={}
    )


def test_answer_question_returns_contexts_aligned_with_sources(monkeypatch):
    chunks = [make_chunk("alpha text", "a.md", 0), make_chunk("beta text", "b.md", 1)]
    monkeypatch.setattr(query_module, "_resolve_candidates", lambda *args, **kwargs: chunks)

    result = query_module.answer_question(
        adapter=object(),
        llm_provider=FakeLLM(),
        question="a question",
        k=2,
        doc_type="primary",
        mode=RetrievalMode.VECTOR,
        use_reranker=False,
    )

    assert result["answer"] == "an answer"
    assert result["sources"] == ["a.md", "b.md"]
    assert result["contexts"] == ["alpha text", "beta text"]
    assert len(result["contexts"]) == len(result["sources"])


class RecordingLLM(LLMProvider):
    def __init__(self):
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return "an answer"


def test_answer_question_uses_the_prompt_settings_from_config(monkeypatch):
    """The wiring from config.llm.prompt to the model: the one place the settings could be
    silently ignored."""
    chunks = [make_chunk("alpha text", "a.md", 0)]
    monkeypatch.setattr(query_module, "_resolve_candidates", lambda *args, **kwargs: chunks)
    prompt = PromptConfig(template="Q={question}|C={context}", source_format="<{source}>{text}")
    config = AppConfig(llm=LLMConfig(prompt=prompt))
    llm = RecordingLLM()

    query_module.answer_question(
        adapter=object(),
        llm_provider=llm,
        question="a question",
        k=1,
        doc_type="primary",
        mode=RetrievalMode.VECTOR,
        use_reranker=False,
        config=config,
    )

    assert llm.prompts == ["Q=a question|C=<a.md>alpha text"]
