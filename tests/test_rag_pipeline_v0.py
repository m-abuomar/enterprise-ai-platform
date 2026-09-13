"""Tests for src/rag_pipeline_v0.py.

This is the first test coverage run_pipeline() has ever had — even
before Story 1.2, its orchestration logic (loop per document, call
reconcile_source_chunks once per doc, default the embedder from env
when none is passed) was only ever exercised via manual smoke tests.

Everything is mocked at the names rag_pipeline_v0 imports directly
(load_documents, get_chunking_strategy, ChromaAdapter,
reconcile_source_chunks, get_embedding_provider_from_env) — this
module binds those names into its own namespace at import time, so
monkeypatch.setattr targets src.rag_pipeline_v0's copies, not the
original modules.
"""

from unittest.mock import MagicMock

from langchain_core.documents import Document

import src.rag_pipeline_v0 as pipeline_module
from src.chunking import Chunk
from src.embeddings import EmbeddingProvider


class FakeEmbedder(EmbeddingProvider):
    name = "fake"

    @property
    def dimension(self) -> int:
        return 3

    def embed(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


def make_fake_strategy(chunks_by_source: dict[str, list[Chunk]]):
    """Returns a fake strategy whose .chunk() looks up pre-built
    Chunk lists by source_id, so each test controls exactly what
    chunks each document produces without invoking real splitters."""
    fake_strategy = MagicMock()
    fake_strategy.name = "recursive"
    fake_strategy.chunk.side_effect = lambda text, source_id, **kw: chunks_by_source[source_id]
    return fake_strategy


def test_run_pipeline_reconciles_once_per_document(monkeypatch):
    docs = [
        Document(page_content="content A", metadata={"source": "a.md"}),
        Document(page_content="content B", metadata={"source": "b.md"}),
    ]
    chunks_a = [Chunk(id="a.md::1", text="content A", source_id="a.md", chunk_index=0, metadata={})]
    chunks_b = [Chunk(id="b.md::1", text="content B", source_id="b.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(pipeline_module, "load_documents", lambda source_dir: docs)
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy",
        lambda *a, **kw: make_fake_strategy({"a.md": chunks_a, "b.md": chunks_b}),
    )

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {"documents": [[]], "metadatas": [[]], "distances": [[]]}
    monkeypatch.setattr(pipeline_module, "ChromaAdapter", MagicMock(return_value=fake_adapter))

    reconcile_calls = []

    def fake_reconcile(adapter, source_id, new_chunks):
        reconcile_calls.append((source_id, new_chunks))
        return {"source_id": source_id, "upserted": len(new_chunks), "deleted": 0}

    monkeypatch.setattr(pipeline_module, "reconcile_source_chunks", fake_reconcile)

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything", embedder=FakeEmbedder())

    assert len(reconcile_calls) == 2
    assert reconcile_calls[0] == ("a.md", chunks_a)
    assert reconcile_calls[1] == ("b.md", chunks_b)
    fake_adapter.connect.assert_called_once()


def test_run_pipeline_uses_explicit_embedder_when_passed(monkeypatch):
    monkeypatch.setattr(pipeline_module, "load_documents", lambda source_dir: [])
    monkeypatch.setattr(
        pipeline_module, "get_chunking_strategy", lambda *a, **kw: make_fake_strategy({})
    )

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {"documents": [[]], "metadatas": [[]], "distances": [[]]}
    fake_chroma_adapter_cls = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "ChromaAdapter", fake_chroma_adapter_cls)

    from_env_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(pipeline_module, "get_embedding_provider_from_env", from_env_spy)

    explicit_embedder = FakeEmbedder()
    pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=explicit_embedder
    )

    from_env_spy.assert_not_called()
    fake_chroma_adapter_cls.assert_called_once_with(explicit_embedder)


def test_run_pipeline_defaults_embedder_from_env_when_not_passed(monkeypatch):
    monkeypatch.setattr(pipeline_module, "load_documents", lambda source_dir: [])
    monkeypatch.setattr(
        pipeline_module, "get_chunking_strategy", lambda *a, **kw: make_fake_strategy({})
    )

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {"documents": [[]], "metadatas": [[]], "distances": [[]]}
    fake_chroma_adapter_cls = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "ChromaAdapter", fake_chroma_adapter_cls)

    env_embedder = FakeEmbedder()
    monkeypatch.setattr(
        pipeline_module, "get_embedding_provider_from_env", MagicMock(return_value=env_embedder)
    )

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything")  # no embedder passed

    fake_chroma_adapter_cls.assert_called_once_with(env_embedder)


def test_run_pipeline_returns_query_results(monkeypatch):
    monkeypatch.setattr(pipeline_module, "load_documents", lambda source_dir: [])
    monkeypatch.setattr(
        pipeline_module, "get_chunking_strategy", lambda *a, **kw: make_fake_strategy({})
    )

    fake_adapter = MagicMock()
    expected_results = {
        "documents": [["some doc"]],
        "metadatas": [[{"source": "a.md"}]],
        "distances": [[0.1]],
    }
    fake_adapter.query.return_value = expected_results
    monkeypatch.setattr(pipeline_module, "ChromaAdapter", MagicMock(return_value=fake_adapter))

    result = pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

    assert result == expected_results
    fake_adapter.query.assert_called_once_with("anything", k=3)


def test_run_pipeline_empty_corpus_no_reconcile_calls(monkeypatch):
    """No documents loaded -> no reconciliation calls, but the
    pipeline still connects and queries without erroring."""
    monkeypatch.setattr(pipeline_module, "load_documents", lambda source_dir: [])
    monkeypatch.setattr(
        pipeline_module, "get_chunking_strategy", lambda *a, **kw: make_fake_strategy({})
    )

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {"documents": [[]], "metadatas": [[]], "distances": [[]]}
    monkeypatch.setattr(pipeline_module, "ChromaAdapter", MagicMock(return_value=fake_adapter))

    reconcile_spy = MagicMock()
    monkeypatch.setattr(pipeline_module, "reconcile_source_chunks", reconcile_spy)

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything", embedder=FakeEmbedder())

    reconcile_spy.assert_not_called()
    fake_adapter.connect.assert_called_once()
    fake_adapter.query.assert_called_once()
