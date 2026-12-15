"""Regression test (1.6.3): answer_question() returns the retrieved chunk texts
("contexts") in the same order as "sources", so evaluation can score exactly what the
pipeline used."""

from eai.chunking.base import Chunk
from eai.llm.base import LLMProvider
from eai.rag import pipeline as rag_pipeline
from eai.settings import AppConfig, LLMConfig, PromptConfig, RetrievalMode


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
    monkeypatch.setattr(rag_pipeline, "_resolve_candidates", lambda *args, **kwargs: chunks)
    prompt = PromptConfig(template="Q={question}|C={context}", source_format="<{source}>{text}")
    config = AppConfig(llm=LLMConfig(prompt=prompt))
    llm = RecordingLLM()

    rag_pipeline.answer_question(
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
