"""Tests for src/eai/rag/ingestion.py (run_pipeline).

Everything is mocked at the names the module imports directly (load_documents,
get_chunking_strategy_from_config, get_adapter_from_config, reconcile_source_chunks,
get_embedding_provider_from_config, AppConfig): the module binds them into its own namespace,
so monkeypatch.setattr targets eai.rag.ingestion's copies. load_documents() returns a
(documents, IngestionResult) tuple, and every fake adapter sets get_all_known_sources
because run_pipeline() does set arithmetic on it.
"""

from unittest.mock import ANY, MagicMock

import eai.rag.ingestion as ingestion_module
from eai.chunking.chunk import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.loaders.document import LoadedDocument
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
        ingestion_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({"a.md": chunks_a, "b.md": chunks_b}),
    )

    fake_adapter = make_fake_adapter()
    monkeypatch.setattr(
        ingestion_module, "get_adapter_from_config", MagicMock(return_value=fake_adapter)
    )

    reconcile_calls = []

    def fake_reconcile(adapter, source_id, new_chunks):
        reconcile_calls.append((source_id, new_chunks))
        return {"source_id": source_id, "upserted": len(new_chunks), "deleted": 0}

    monkeypatch.setattr(ingestion_module, "reconcile_source_chunks", fake_reconcile)

    fake_adapter.get_all_known_sources.return_value = {"a.md", "b.md"}

    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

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
        ingestion_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )

    fake_strategy = MagicMock()
    fake_strategy.name = "recursive"
    fake_strategy.chunk.return_value = chunks_a
    monkeypatch.setattr(
        ingestion_module, "get_chunking_strategy_from_config", lambda *a, **kw: fake_strategy
    )

    fake_adapter = make_fake_adapter()
    monkeypatch.setattr(
        ingestion_module, "get_adapter_from_config", MagicMock(return_value=fake_adapter)
    )
    monkeypatch.setattr(
        ingestion_module,
        "reconcile_source_chunks",
        MagicMock(return_value={"upserted": 1, "deleted": 0}),
    )

    ingestion_module.run_pipeline(source_dir="fake_dir", test_query="q?")

    _, kwargs = fake_strategy.chunk.call_args
    assert kwargs.get("metadata") == {"source": "a.md", "doc_type": "primary"}


def test_run_pipeline_uses_explicit_embedder_when_passed(monkeypatch):
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(ingestion_module, "get_adapter_from_config", fake_get_adapter)

    from_config_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(ingestion_module, "get_embedding_provider_from_config", from_config_spy)

    explicit_embedder = FakeEmbedder()
    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=explicit_embedder
    )

    from_config_spy.assert_not_called()
    fake_get_adapter.assert_called_once_with(ANY, explicit_embedder)


def test_run_pipeline_defaults_embedder_from_config_when_not_passed(monkeypatch):
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(ingestion_module, "get_adapter_from_config", fake_get_adapter)

    config_embedder = FakeEmbedder()
    monkeypatch.setattr(
        ingestion_module,
        "get_embedding_provider_from_config",
        MagicMock(return_value=config_embedder),
    )

    ingestion_module.run_pipeline(source_dir="notes", test_query="anything")

    fake_get_adapter.assert_called_once_with(ANY, config_embedder)


def test_run_pipeline_uses_configured_vector_db(monkeypatch):
    """The headline 1.2.6 change for this module: the adapter is no
    longer hardcoded to Chroma — config.vector_db selects it via
    get_adapter."""
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(ingestion_module, "get_adapter_from_config", fake_get_adapter)

    embedder = FakeEmbedder()
    config = AppConfig(vector_db="qdrant")

    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=embedder, config=config
    )

    fake_get_adapter.assert_called_once_with(config, embedder)


def test_run_pipeline_config_none_loads_app_config(monkeypatch):
    """config=None must trigger AppConfig.load() — the path every real
    call site (including this module's own __main__ block) relies on
    when it doesn't build a config explicitly."""
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(ingestion_module, "get_adapter_from_config", fake_get_adapter)

    sentinel_config = AppConfig(vector_db="pgvector")
    fake_load = MagicMock(return_value=sentinel_config)
    monkeypatch.setattr(ingestion_module.AppConfig, "load", fake_load)

    embedder = FakeEmbedder()
    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=embedder, config=None
    )

    fake_load.assert_called_once()
    fake_get_adapter.assert_called_once_with(sentinel_config, embedder)


def test_run_pipeline_returns_query_results(monkeypatch):
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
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
    monkeypatch.setattr(
        ingestion_module, "get_adapter_from_config", MagicMock(return_value=fake_adapter)
    )

    result = ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

    assert result == expected_results
    fake_adapter.query.assert_called_once_with("anything", k=3)


def test_run_pipeline_empty_corpus_no_reconcile_calls(monkeypatch):
    """No documents loaded -> no reconciliation calls, but the
    pipeline still connects and queries without erroring."""
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    monkeypatch.setattr(
        ingestion_module, "get_adapter_from_config", MagicMock(return_value=fake_adapter)
    )

    reconcile_spy = MagicMock()
    monkeypatch.setattr(ingestion_module, "reconcile_source_chunks", reconcile_spy)

    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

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
        ingestion_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({"keep.md": chunks_keep}),
    )
    monkeypatch.setattr(
        ingestion_module,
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
    monkeypatch.setattr(
        ingestion_module, "get_adapter_from_config", MagicMock(return_value=fake_adapter)
    )

    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

    fake_adapter.get_ids_for_source.assert_called_once_with("deleted.md")
    fake_adapter.delete.assert_called_once_with({"deleted.md::1", "deleted.md::2"})


def test_run_pipeline_skips_delete_when_no_sources_removed(monkeypatch):
    """known_sources == seen_sources -> no deletion calls at all, not
    even an empty-set delete() call."""
    docs = [LoadedDocument(content="content", metadata={"source": "a.md"})]
    chunks_a = [Chunk(id="a.md::1", text="content", source_id="a.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({"a.md": chunks_a}),
    )
    monkeypatch.setattr(
        ingestion_module,
        "reconcile_source_chunks",
        lambda adapter, source_id, new_chunks: {
            "source_id": source_id,
            "upserted": len(new_chunks),
            "deleted": 0,
        },
    )

    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = {"a.md"}  # exactly matches seen_sources
    monkeypatch.setattr(
        ingestion_module, "get_adapter_from_config", MagicMock(return_value=fake_adapter)
    )

    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=FakeEmbedder()
    )

    fake_adapter.get_ids_for_source.assert_not_called()
    fake_adapter.delete.assert_not_called()


def test_run_pipeline_uses_passed_strategy_and_adapter_without_resolving_from_config(monkeypatch):
    """Explicit strategy/adapter should bypass get_chunking_strategy_from_config()
    and get_adapter() entirely — mirrors the existing embedder-override test."""
    docs = [LoadedDocument(content="content", metadata={"source": "a.md"})]
    chunks_a = [Chunk(id="a.md::1", text="content", source_id="a.md", chunk_index=0, metadata={})]

    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: (docs, make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "reconcile_source_chunks",
        lambda adapter, source_id, new_chunks: {
            "source_id": source_id,
            "upserted": len(new_chunks),
            "deleted": 0,
        },
    )

    from_config_strategy_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(
        ingestion_module, "get_chunking_strategy_from_config", from_config_strategy_spy
    )
    get_adapter_spy = MagicMock(side_effect=AssertionError("should not be called"))
    monkeypatch.setattr(ingestion_module, "get_adapter_from_config", get_adapter_spy)

    explicit_strategy = make_fake_strategy({"a.md": chunks_a})
    explicit_adapter = make_fake_adapter()
    explicit_adapter.get_all_known_sources.return_value = {"a.md"}

    ingestion_module.run_pipeline(
        source_dir="notes",
        test_query="anything",
        embedder=FakeEmbedder(),
        strategy=explicit_strategy,
        adapter=explicit_adapter,
    )

    from_config_strategy_spy.assert_not_called()
    get_adapter_spy.assert_not_called()
    explicit_adapter.connect.assert_called_once()


def test_run_pipeline_passes_the_config_to_get_adapter_from_config(monkeypatch):
    monkeypatch.setattr(
        ingestion_module, "load_documents", lambda source_dir: ([], make_fake_ingestion_result())
    )
    monkeypatch.setattr(
        ingestion_module,
        "get_chunking_strategy_from_config",
        lambda *a, **kw: make_fake_strategy({}),
    )
    fake_adapter = make_fake_adapter()
    fake_adapter.get_all_known_sources.return_value = set()
    fake_get_adapter = MagicMock(return_value=fake_adapter)
    monkeypatch.setattr(ingestion_module, "get_adapter_from_config", fake_get_adapter)

    embedder = FakeEmbedder()
    config = AppConfig.model_validate(
        {"retrieval": {"max_results": 7}, "hybrid_search": {"candidate_depth": 7}}
    )
    ingestion_module.run_pipeline(
        source_dir="notes", test_query="anything", embedder=embedder, config=config
    )

    fake_get_adapter.assert_called_once_with(config, embedder)
