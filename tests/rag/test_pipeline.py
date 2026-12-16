"""Tests for src/eai/rag/pipeline.py.

This is the first test coverage run_pipeline() has ever had — even
before Story 1.2, its orchestration logic (loop per document, call
reconcile_source_chunks once per doc, default the embedder and vector
DB adapter from AppConfig when not passed explicitly) was only ever
exercised via manual smoke tests.

Everything is mocked at the names the pipeline module imports directly
(load_documents, get_chunking_strategy_from_config, get_adapter,
reconcile_source_chunks, get_embedding_provider_from_config,
AppConfig) — this module binds those names into its own namespace at
import time, so monkeypatch.setattr targets eai.rag.pipeline's
copies, not the original modules.

As of 1.2.6: the vector DB adapter is resolved via get_adapter(
config.vector_db, embedder) rather than a hardcoded ChromaAdapter —
config.vector_db is what selects Chroma/Qdrant/pgvector now. See
src/eai/settings/ and notes/embeddings-chunking-overview.md.

As of 1.3.4: load_documents() returns a (list[LoadedDocument],
IngestionResult) tuple, not a bare list — every mock below returns
that shape via make_fake_ingestion_result(), since run_pipeline() now
calls ingestion_result.summary() unconditionally. Also,
get_chunking_strategy (name + **kwargs factory) was replaced at this
module's call site by get_chunking_strategy_from_config(config) — a
single-argument config-first wrapper (see eai/chunking/base.py) — so every
monkeypatch below targets that name instead. Every fake_adapter also
sets get_all_known_sources.return_value explicitly, since run_pipeline()
now calls it unconditionally for orphan-cleanup detection, and a plain
MagicMock's default return value isn't set-subtractable.
"""

from unittest.mock import MagicMock

import pytest

import eai.rag.pipeline as pipeline_module
from eai.chunking.base import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.loaders.base import LoadedDocument
from eai.settings import AppConfig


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


def make_fake_adapter(query_result=None):
    fake_adapter = MagicMock()
    fake_adapter.query.return_value = query_result or {
        "documents": [[]],
        "metadatas": [[]],
        "distances": [[]],
    }
    return fake_adapter


def make_fake_ingestion_result():
    """Minimal stand-in for IngestionResult — run_pipeline() only calls
    .summary() on whatever load_documents() returns as its second
    tuple element, so that's the only method these tests need to fake."""
    result = MagicMock()
    result.summary.return_value = "fake ingestion summary"
    return result


def test_run_pipeline_reconciles_once_per_document(monkeypatch):
    docs = [
        LoadedDocument(content="content A", metadata={"source": "a.md"}),
        LoadedDocument(content="content B", metadata={"source": "b.md"}),
    ]
    chunks_a = [Chunk(id="a.md::1", text="content A", source_id="a.md", chunk_index=0, metadata={})]
    chunks_b = [Chunk(id="b.md::1", text="content B", source_id="b.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({"a.md": chunks_a, "b.md": chunks_b}),
    )

    fake_adapter = make_fake_adapter()
    monkeypatch.setattr(pipeline_module, "get_adapter", MagicMock(return_value=fake_adapter))

    reconcile_calls = []

    def fake_reconcile(adapter, source_id, new_chunks):
        reconcile_calls.append((source_id, new_chunks))
        return {"source_id": source_id, "upserted": len(new_chunks), "deleted": 0}

    monkeypatch.setattr(pipeline_module, "reconcile_source_chunks", fake_reconcile)

    fake_adapter.get_all_known_sources.return_value = {"a.md", "b.md"}

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything", embedder=FakeEmbedder())

    assert len(reconcile_calls) == 2
    assert reconcile_calls[0] == ("a.md", chunks_a)
    assert reconcile_calls[1] == ("b.md", chunks_b)
    fake_adapter.connect.assert_called_once()


def test_run_pipeline_passes_document_metadata_to_chunking_strategy(monkeypatch):
    """Regression test for the 1.4.4 bug: strategy.chunk() was being
    called without metadata=doc.metadata at all, so doc_type (and
    anything else set on doc.metadata, e.g. by infer_doc_type()) never
    reached stored chunks. See notes/rag-v1-retrieval-generation-overview.md,
    1.4.4 Decisions."""
    docs = [
        LoadedDocument(
            content="content A",
            metadata={"source": "a.md", "doc_type": "primary"},
        ),
    ]
    chunks_a = [Chunk(id="a.md::1", text="content A", source_id="a.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )

    fake_strategy = MagicMock()
    fake_strategy.name = "recursive"
    fake_strategy.chunk.return_value = chunks_a
    monkeypatch.setattr(
        pipeline_module, "get_chunking_strategy_from_config", lambda *a, **kw: fake_strategy
    )

    fake_adapter = make_fake_adapter()
    monkeypatch.setattr(pipeline_module, "get_adapter", MagicMock(return_value=fake_adapter))
    monkeypatch.setattr(
        pipeline_module,
        "reconcile_source_chunks",
        MagicMock(return_value={"upserted": 1, "deleted": 0}),
    )

    pipeline_module.run_pipeline(source_dir="fake_dir", test_query="q?")

    _, kwargs = fake_strategy.chunk.call_args
    assert kwargs.get("metadata") == {"source": "a.md", "doc_type": "primary"}


def test_run_pipeline_uses_explicit_embedder_when_passed(monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "get_adapter", fake_get_adapter)

    from_config_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(pipeline_module, "get_embedding_provider_from_config", from_config_spy)

    explicit_embedder = FakeEmbedder()
    pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=explicit_embedder
    )

    from_config_spy.assert_not_called()
    fake_get_adapter.assert_called_once_with("chroma", explicit_embedder, max_results=50)


def test_run_pipeline_defaults_embedder_from_config_when_not_passed(monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "get_adapter", fake_get_adapter)

    config_embedder = FakeEmbedder()
    monkeypatch.setattr(
        pipeline_module,
        "get_embedding_provider_from_config",
        MagicMock(return_value=config_embedder),
    )

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything")

    fake_get_adapter.assert_called_once_with("chroma", config_embedder, max_results=50)


def test_run_pipeline_uses_configured_vector_db(monkeypatch):
    """The headline 1.2.6 change for this module: the adapter is no
    longer hardcoded to Chroma — config.vector_db selects it via
    get_adapter."""
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "get_adapter", fake_get_adapter)

    embedder = FakeEmbedder()
    config = AppConfig(vector_db="qdrant")

    pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=embedder, config=config
    )

    fake_get_adapter.assert_called_once_with("qdrant", embedder, max_results=50)


def test_run_pipeline_config_none_loads_app_config(monkeypatch):
    """config=None must trigger AppConfig.load() — the path every real
    call site (including this module's own __main__ block) relies on
    when it doesn't build a config explicitly."""
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "get_adapter", fake_get_adapter)

    sentinel_config = AppConfig(vector_db="pgvector")
    fake_load = MagicMock(return_value=sentinel_config)
    monkeypatch.setattr(pipeline_module.AppConfig, "load", fake_load)

    embedder = FakeEmbedder()
    pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=embedder, config=None
    )

    fake_load.assert_called_once()
    fake_get_adapter.assert_called_once_with("pgvector", embedder, max_results=50)


def test_run_pipeline_returns_query_results(monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    expected_results = {
        "documents": [["some doc"]],
        "metadatas": [[{"source": "a.md"}]],
        "distances": [[0.1]],
    }
    fake_adapter = make_fake_adapter(query_result=expected_results)
    fake_adapter.get_all_known_sources.return_value = set()
    monkeypatch.setattr(pipeline_module, "get_adapter", MagicMock(return_value=fake_adapter))

    result = pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

    assert result == expected_results
    fake_adapter.query.assert_called_once_with("anything", k=3)


def test_run_pipeline_empty_corpus_no_reconcile_calls(monkeypatch):
    """No documents loaded -> no reconciliation calls, but the
    pipeline still connects and queries without erroring."""
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    monkeypatch.setattr(pipeline_module, "get_adapter", MagicMock(return_value=fake_adapter))

    reconcile_spy = MagicMock()
    monkeypatch.setattr(pipeline_module, "reconcile_source_chunks", reconcile_spy)

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything", embedder=FakeEmbedder())

    reconcile_spy.assert_not_called()
    fake_adapter.connect.assert_called_once()
    fake_adapter.query.assert_called_once()


def test_run_pipeline_removes_chunks_for_sources_deleted_from_disk(monkeypatch):
    """Regression test for 1.3.4's orphan-cleanup path — a source known
    to the vector DB but absent from this run's documents (i.e. deleted
    from disk) should have its chunks removed via adapter.delete(),
    using adapter.get_ids_for_source() to resolve which IDs to delete."""
    docs = [LoadedDocument(content="still here", metadata={"source": "keep.md"})]
    chunks_keep = [
        Chunk(id="keep.md::1", text="still here", source_id="keep.md", chunk_index=0, metadata={})
    ]

    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({"keep.md": chunks_keep}),
    )
    monkeypatch.setattr(
        pipeline_module,
        "reconcile_source_chunks",
        lambda adapter, source_id, new_chunks: {
            "source_id": source_id,
            "upserted": len(new_chunks),
            "deleted": 0,
        },
    )

    fake_adapter = make_fake_adapter()
    # DB knows about "keep.md" (still on disk) AND "deleted.md" (no
    # longer among this run's documents) — the diff should isolate
    # exactly "deleted.md" for cleanup.
    fake_adapter.get_all_known_sources.return_value = {"keep.md", "deleted.md"}
    fake_adapter.get_ids_for_source.return_value = {"deleted.md::1", "deleted.md::2"}
    monkeypatch.setattr(pipeline_module, "get_adapter", MagicMock(return_value=fake_adapter))

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything", embedder=FakeEmbedder())

    fake_adapter.get_ids_for_source.assert_called_once_with("deleted.md")
    fake_adapter.delete.assert_called_once_with({"deleted.md::1", "deleted.md::2"})


def test_run_pipeline_skips_delete_when_no_sources_removed(monkeypatch):
    """known_sources == seen_sources -> no deletion calls at all, not
    even an empty-set delete() call."""
    docs = [LoadedDocument(content="content", metadata={"source": "a.md"})]
    chunks_a = [Chunk(id="a.md::1", text="content", source_id="a.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({"a.md": chunks_a}),
    )
    monkeypatch.setattr(
        pipeline_module,
        "reconcile_source_chunks",
        lambda adapter, source_id, new_chunks: {
            "source_id": source_id,
            "upserted": len(new_chunks),
            "deleted": 0,
        },
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = {"a.md"}  # exactly matches seen_sources
    monkeypatch.setattr(pipeline_module, "get_adapter", MagicMock(return_value=fake_adapter))

    pipeline_module.run_pipeline(source_dir="notes", test_query="anything", embedder=FakeEmbedder())

    fake_adapter.get_ids_for_source.assert_not_called()
    fake_adapter.delete.assert_not_called()


def test_run_pipeline_uses_passed_strategy_and_adapter_without_resolving_from_config(monkeypatch):
    """Explicit strategy/adapter should bypass get_chunking_strategy_from_config()
    and get_adapter() entirely — mirrors the existing embedder-override test."""
    docs = [LoadedDocument(content="content", metadata={"source": "a.md"})]
    chunks_a = [Chunk(id="a.md::1", text="content", source_id="a.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "reconcile_source_chunks",
        lambda adapter, source_id, new_chunks: {
            "source_id": source_id,
            "upserted": len(new_chunks),
            "deleted": 0,
        },
    )

    from_config_strategy_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(
        pipeline_module, "get_chunking_strategy_from_config", from_config_strategy_spy
    )
    get_adapter_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(pipeline_module, "get_adapter", get_adapter_spy)

    explicit_strategy = make_fake_strategy({"a.md": chunks_a})
    explicit_adapter = make_fake_adapter()
    explicit_adapter.get_all_known_sources.return_value = {"a.md"}

    pipeline_module.run_pipeline(
        source_dir="notes",
        test_query="anything",
        embedder=FakeEmbedder(),
        strategy=explicit_strategy,
        adapter=explicit_adapter,
    )

    from_config_strategy_spy.assert_not_called()
    get_adapter_spy.assert_not_called()
    explicit_adapter.connect.assert_called_once()


def test_answer_question_uses_config_defaults_when_not_passed(monkeypatch):
    import eai.rag.pipeline as pipeline_module

    fake_config = MagicMock()
    fake_config.retrieval.top_k = 5
    fake_config.retrieval.doc_type = "primary"
    fake_config.retrieval.mode = "vector"
    fake_config.reranker.enabled = False
    monkeypatch.setattr(pipeline_module.AppConfig, "load", MagicMock(return_value=fake_config))

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {
        "documents": [["some chunk text"]],
        "metadatas": [[{"source": "oci-compute.md", "doc_type": "primary"}]],
        "ids": [["oci-compute.md::1"]],
    }
    fake_llm_provider = MagicMock()
    fake_llm_provider.answer_from_context.return_value = "the answer"

    result = pipeline_module.answer_question(fake_adapter, fake_llm_provider, "a question?")

    fake_adapter.query.assert_called_once_with("a question?", k=5, doc_type="primary")
    assert result["answer"] == "the answer"
    assert result["sources"] == ["oci-compute.md"]
    assert len(result["contexts"]) == len(result["sources"])


def test_answer_question_explicit_args_override_config(monkeypatch):
    import eai.rag.pipeline as pipeline_module

    from_config_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(pipeline_module.AppConfig, "load", from_config_spy)

    fake_adapter = MagicMock()
    fake_adapter.query.return_value = {
        "documents": [["chunk"]],
        "metadatas": [[{"source": "x.md", "doc_type": "meta"}]],
        "ids": [["x.md::1"]],
    }
    fake_llm_provider = MagicMock()
    fake_llm_provider.answer_from_context.return_value = "answer"

    pipeline_module.answer_question(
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
    candidates = pipeline_module._resolve_candidates(
        fake_adapter, "q", pipeline_module.RetrievalMode.VECTOR, "primary", 5, False, 50, 60
    )
    assert len(candidates) == 1
    assert candidates[0].text == "text a"
    fake_adapter.query.assert_called_once_with("q", k=5, doc_type="primary")


def test_resolve_candidates_keyword_mode_uses_get_all_chunks():
    fake_adapter = MagicMock()
    chunk_a = Chunk(id="a", text="relevant text", source_id="x.md", chunk_index=0, metadata={})
    fake_adapter.get_all_chunks.return_value = [chunk_a]
    candidates = pipeline_module._resolve_candidates(
        fake_adapter, "relevant", pipeline_module.RetrievalMode.KEYWORD, "primary", 5, False, 50, 60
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
    candidates = pipeline_module._resolve_candidates(
        fake_adapter, "q", pipeline_module.RetrievalMode.ALL, None, 5, True, 50, 60
    )
    assert len(candidates) == 3


def test_answer_question_mode_all_without_reranker_raises():
    fake_adapter = MagicMock()
    fake_adapter.get_all_chunks.return_value = []
    with pytest.raises(ValueError, match="relies on the reranker"):
        pipeline_module.answer_question(
            fake_adapter, MagicMock(), "q", k=3, doc_type=None, mode="all", use_reranker=False
        )


def test_run_pipeline_passes_the_configured_max_results_to_get_adapter(monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        pipeline_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )
    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(pipeline_module, "get_adapter", fake_get_adapter)

    embedder = FakeEmbedder()
    config = AppConfig.model_validate(
        {"retrieval": {"max_results": 7}, "hybrid_search": {"candidate_depth": 7}}
    )
    pipeline_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=embedder, config=config
    )

    fake_get_adapter.assert_called_once_with("chroma", embedder, max_results=7)
