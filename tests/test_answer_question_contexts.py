"""Regression test (1.6.3): answer_question() returns the retrieved chunk texts
("contexts") in the same order as "sources", so evaluation can score exactly what the
pipeline used."""

from eai import rag_pipeline
from eai.chunking.base import Chunk
from eai.llm.base import LLMProvider
from eai.settings import RetrievalMode


class FakeLLM(LLMProvider):
    def generate(self, prompt):
        return "an answer"


def make_chunk(text, source, index):
    return Chunk(
        id=f"{source}::{index}", text=text, source_id=source, chunk_index=index, metadata={}
    )


def test_answer_question_returns_contexts_aligned_with_sources(monkeypatch):
    chunks = [make_chunk("alpha text", "a.md", 0), make_chunk("beta text", "b.md", 1)]
    monkeypatch.setattr(rag_pipeline, "_resolve_candidates", lambda *args, **kwargs: chunks)

    result = rag_pipeline.answer_question(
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
