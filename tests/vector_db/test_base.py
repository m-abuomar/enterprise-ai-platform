"""Tests for src/eai/vector_db/base.py and what all adapters share.

As of 1.2.4, each adapter (ChromaAdapter/QdrantAdapter/PgvectorAdapter)
implements its DB logic directly — there's no more separate
chroma_store/qdrant_store/pgvector_store module to monkeypatch as a
thin-wrapper indirection layer. Tests here mock at the actual boundary
instead: the DB client library each adapter imports (chromadb.HttpClient,
QdrantClient, psycopg2.connect), or the adapter's own internal
attributes (self.collection, self.client, self.conn) directly for
upsert/query/delete behavior once "connected".

Every adapter now also requires an EmbeddingProvider at construction
(embedder.dimension varies by provider) — FakeEmbedder in vector_db_helpers.py is a
minimal stand-in so these stay unit tests, no real model loading.
"""

from unittest.mock import MagicMock

import pytest

from eai.chunking.chunk import Chunk
from eai.settings import AppConfig
from eai.vector_db.adapters import chroma as chroma_module
from eai.vector_db.adapters import pgvector as pgvector_module
from eai.vector_db.adapters import qdrant as qdrant_module
from eai.vector_db.base import (
    VectorDBAdapter,
    get_adapter,
    get_adapter_from_config,
    get_all_adapters,
    reconcile_source_chunks,
)
from tests.vector_db.vector_db_helpers import FakeEmbedder

# --- get_all_adapters / get_adapter ---


def test_get_all_adapters_returns_all_three():
    adapters = get_all_adapters(FakeEmbedder())
    names = {a.name for a in adapters}
    assert names == {"chroma", "qdrant", "pgvector"}


def test_get_all_adapters_returns_fresh_instances():
    embedder = FakeEmbedder()
    first_call = get_all_adapters(embedder)
    second_call = get_all_adapters(embedder)
    assert first_call[0] is not second_call[0]


def test_get_all_adapters_share_same_embedder_instance():
    embedder = FakeEmbedder()
    adapters = get_all_adapters(embedder)
    assert all(a.embedder is embedder for a in adapters)


def test_get_adapter_unknown_name_raises():
    with pytest.raises(ValueError, match="Unknown vector DB adapter"):
        get_adapter("nonexistent_db", FakeEmbedder())


# --- reconcile_source_chunks (1.2.4 — re-chunking on document edit) ---


def test_reconcile_source_chunks_deletes_orphans_and_upserts():
    fake_adapter = MagicMock()
    fake_adapter.get_ids_for_source.return_value = {
        "src.md::old1",
        "src.md::old2",
        "src.md::keep",
    }
    fake_adapter.delete.return_value = 2  # 2 orphaned IDs get deleted
    fake_adapter.upsert.return_value = 2

    new_chunks = [
        Chunk(id="src.md::keep", text="unchanged", source_id="src.md", chunk_index=0, metadata={}),
        Chunk(
            id="src.md::new1",
            text="edited paragraph",
            source_id="src.md",
            chunk_index=1,
            metadata={},
        ),
    ]

    result = reconcile_source_chunks(fake_adapter, "src.md", new_chunks)

    fake_adapter.delete.assert_called_once_with({"src.md::old1", "src.md::old2"})
    fake_adapter.upsert.assert_called_once_with(new_chunks)
    assert result == {"source_id": "src.md", "upserted": 2, "deleted": 2}


def test_reconcile_source_chunks_no_orphans_skips_delete():
    fake_adapter = MagicMock()
    fake_adapter.get_ids_for_source.return_value = {"src.md::keep"}
    fake_adapter.upsert.return_value = 1

    new_chunks = [
        Chunk(id="src.md::keep", text="unchanged", source_id="src.md", chunk_index=0, metadata={})
    ]

    result = reconcile_source_chunks(fake_adapter, "src.md", new_chunks)

    fake_adapter.delete.assert_not_called()
    assert result == {"source_id": "src.md", "upserted": 1, "deleted": 0}


def test_reconcile_source_chunks_new_document_no_existing_ids():
    fake_adapter = MagicMock()
    fake_adapter.get_ids_for_source.return_value = set()
    fake_adapter.upsert.return_value = 1

    new_chunks = [
        Chunk(id="new.md::abc1", text="brand new", source_id="new.md", chunk_index=0, metadata={})
    ]

    result = reconcile_source_chunks(fake_adapter, "new.md", new_chunks)

    fake_adapter.delete.assert_not_called()
    assert result == {"source_id": "new.md", "upserted": 1, "deleted": 0}


@pytest.mark.parametrize(
    "call",
    [
        lambda adapter: adapter.get_chunks_for_source("a.md"),
        lambda adapter: adapter.get_chunk("a.md::0"),
        lambda adapter: adapter.get_source_info("a.md"),
    ],
    ids=["get_chunks_for_source", "get_chunk", "get_source_info"],
)
def test_base_adapter_lookups_raise_not_implemented(call):
    with pytest.raises(NotImplementedError):
        call(VectorDBAdapter(FakeEmbedder()))


def test_base_adapter_get_all_sources_info_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        VectorDBAdapter(FakeEmbedder()).get_all_sources_info()


def _qdrant_for_guard():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"
    return adapter


def _pgvector_for_guard():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    adapter.table_name = "capstone_docs"
    return adapter


GUARD_CALLS = {
    "query": lambda adapter: adapter.query("test query", k=1, doc_type="primary"),
    "get_all_chunks": lambda adapter: adapter.get_all_chunks(doc_type="primary"),
}


@pytest.mark.parametrize("method", ["query", "get_all_chunks"])
@pytest.mark.parametrize(
    ("class_name", "build"),
    [("QdrantAdapter", _qdrant_for_guard), ("PgvectorAdapter", _pgvector_for_guard)],
)
def test_the_doc_type_guard_names_the_class_and_the_method(class_name, build, method):
    adapter = build()

    with pytest.raises(NotImplementedError) as info:
        GUARD_CALLS[method](adapter)

    assert str(info.value) == (
        f"{class_name}.{method}() does not support doc_type filtering (Chroma-only)"
    )


NAMES = ["chroma", "qdrant", "pgvector"]


@pytest.mark.parametrize("name", NAMES)
def test_default_max_results_is_50(name):
    assert get_adapter(name, MagicMock()).max_results == 50


@pytest.mark.parametrize("name", NAMES)
def test_get_adapter_forwards_max_results(name):
    assert get_adapter(name, MagicMock(), max_results=7).max_results == 7


def test_get_all_adapters_forwards_max_results():
    assert [a.max_results for a in get_all_adapters(MagicMock(), max_results=9)] == [9, 9, 9]


@pytest.mark.parametrize("name", NAMES)
def test_max_results_below_one_is_rejected(name):
    with pytest.raises(ValueError, match="max_results must be at least 1"):
        get_adapter(name, MagicMock(), max_results=0)


@pytest.mark.parametrize("name", NAMES)
def test_query_above_max_results_raises_before_embedding(name):
    embedder = MagicMock()
    adapter = get_adapter(name, embedder, max_results=10)

    with pytest.raises(ValueError, match="exceeds max_results"):
        adapter.query("question", k=11)

    embedder.embed.assert_not_called()


@pytest.mark.parametrize("name", NAMES)
def test_query_with_k_below_one_raises(name):
    with pytest.raises(ValueError, match="k must be at least 1"):
        get_adapter(name, MagicMock()).query("question", k=0)


def test_constructing_a_subclass_directly_still_enforces_the_cap():
    adapter = chroma_module.ChromaAdapter(MagicMock(), max_results=3)
    with pytest.raises(ValueError, match="exceeds max_results"):
        adapter.query("question", k=4)


def test_get_adapter_from_config_builds_the_configured_adapter_with_the_given_embedder():
    config = AppConfig.model_validate(
        {
            "vector_db": "qdrant",
            "retrieval": {"max_results": 7},
            "hybrid_search": {"candidate_depth": 7},
        }
    )
    embedder = FakeEmbedder()

    adapter = get_adapter_from_config(config, embedder)

    assert (adapter.name, adapter.max_results, adapter.embedder) == ("qdrant", 7, embedder)
