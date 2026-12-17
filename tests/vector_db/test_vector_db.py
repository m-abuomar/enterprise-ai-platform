"""Tests for src/eai/vector_db/base.py and src/eai/vector_db/adapters/.

As of 1.2.4, each adapter (ChromaAdapter/QdrantAdapter/PgvectorAdapter)
implements its DB logic directly — there's no more separate
chroma_store/qdrant_store/pgvector_store module to monkeypatch as a
thin-wrapper indirection layer. Tests here mock at the actual boundary
instead: the DB client library each adapter imports (chromadb.HttpClient,
QdrantClient, psycopg2.connect), or the adapter's own internal
attributes (self.collection, self.client, self.conn) directly for
upsert/query/delete behavior once "connected".

Every adapter now also requires an EmbeddingProvider at construction
(embedder.dimension varies by provider) — FakeEmbedder below is a
minimal stand-in so these stay unit tests, no real model loading.
"""

from unittest.mock import MagicMock

import pytest

import eai.vector_db.adapters  # noqa: F401 — registers all three adapters
from eai.chunking.base import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.vector_db.adapters import chroma as chroma_module
from eai.vector_db.adapters import pgvector as pgvector_module
from eai.vector_db.adapters import qdrant as qdrant_module
from eai.vector_db.base import (
    VectorDBAdapter,
    get_adapter,
    get_all_adapters,
    reconcile_source_chunks,
)


class FakeEmbedder(EmbeddingProvider):
    """Minimal stand-in — fixed 3-dim output, no real model loading."""

    name = "fake"

    @property
    def dimension(self) -> int:
        return 3

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]


def make_chunks() -> list[Chunk]:
    return [
        Chunk(id="src.md::aaa1", text="hello", source_id="src.md", chunk_index=0, metadata={}),
        Chunk(id="src.md::bbb2", text="world", source_id="src.md", chunk_index=1, metadata={}),
    ]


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


# --- ChromaAdapter ---


def test_chroma_adapter_connect(monkeypatch):
    fake_collection = MagicMock()
    fake_client = MagicMock()
    fake_client.get_or_create_collection.return_value = fake_collection
    monkeypatch.setattr(chroma_module.chromadb, "HttpClient", MagicMock(return_value=fake_client))

    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.connect()

    assert adapter.client is fake_client
    assert adapter.collection is fake_collection


def test_chroma_adapter_upsert_builds_correct_payload():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()

    n = adapter.upsert(make_chunks())

    assert n == 2
    _, kwargs = adapter.collection.upsert.call_args
    assert kwargs["ids"] == ["src.md::aaa1", "src.md::bbb2"]
    assert kwargs["documents"] == ["hello", "world"]
    assert kwargs["metadatas"] == [
        {"source": "src.md", "chunk_index": 0},
        {"source": "src.md", "chunk_index": 1},
    ]
    assert len(kwargs["embeddings"]) == 2


def test_chroma_adapter_empty_chunks_upsert_is_noop():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()

    assert adapter.upsert([]) == 0
    adapter.collection.upsert.assert_not_called()


def test_chroma_adapter_upsert_idempotent_ids_across_upserts():
    """Re-indexing the same chunk twice sends the same id both times —
    content-hash IDs make this an overwrite, not a duplicate entry."""
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()

    chunks = [
        Chunk(id="a.md::same1", text="same content", source_id="a.md", chunk_index=0, metadata={})
    ]

    adapter.upsert(chunks)
    ids_first_run = adapter.collection.upsert.call_args.kwargs["ids"]

    adapter.upsert(chunks)
    ids_second_run = adapter.collection.upsert.call_args.kwargs["ids"]

    assert ids_first_run == ids_second_run == ["a.md::same1"]


def test_chroma_adapter_query_calls_collection_query():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.query.return_value = {"documents": [["doc"]]}

    result = adapter.query("test query", k=5)

    _, kwargs = adapter.collection.query.call_args
    assert kwargs["n_results"] == 5
    assert kwargs["where"] is None  # no doc_type passed -> unfiltered, backward compatible
    assert result == {"documents": [["doc"]]}


def test_chroma_adapter_reset_deletes_and_recreates():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    fake_new_collection = MagicMock()
    adapter.client = MagicMock()
    adapter.client.get_or_create_collection.return_value = fake_new_collection
    adapter.collection = MagicMock(name="old_collection")

    adapter.reset()

    adapter.client.delete_collection.assert_called_once()
    assert adapter.collection is fake_new_collection


def test_chroma_adapter_get_ids_for_source():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.get.return_value = {"ids": ["src.md::aaa1", "src.md::bbb2"]}

    ids = adapter.get_ids_for_source("src.md")

    adapter.collection.get.assert_called_once_with(where={"source": "src.md"})
    assert ids == {"src.md::aaa1", "src.md::bbb2"}


def test_chroma_adapter_delete():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()

    n = adapter.delete({"src.md::aaa1", "src.md::bbb2"})

    assert n == 2
    adapter.collection.delete.assert_called_once()


def test_chroma_adapter_delete_empty_set_is_noop():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()

    assert adapter.delete(set()) == 0
    adapter.collection.delete.assert_not_called()


# --- QdrantAdapter ---


def test_stable_point_id_deterministic():
    """Same input string always produces the same point ID."""
    id1 = qdrant_module._stable_point_id("some_chunk_id_0")
    id2 = qdrant_module._stable_point_id("some_chunk_id_0")
    assert id1 == id2


def test_stable_point_id_differs_by_input():
    id1 = qdrant_module._stable_point_id("chunk_a_0")
    id2 = qdrant_module._stable_point_id("chunk_b_0")
    assert id1 != id2


def test_stable_point_id_returns_int():
    assert isinstance(qdrant_module._stable_point_id("chunk_a_0"), int)


def test_qdrant_adapter_connect_creates_collection_if_missing(monkeypatch):
    fake_client = MagicMock()
    fake_client.collection_exists.return_value = False
    monkeypatch.setattr(qdrant_module, "QdrantClient", MagicMock(return_value=fake_client))

    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.connect()

    fake_client.create_collection.assert_called_once()
    assert adapter.collection_name == qdrant_module.DEFAULT_COLLECTION


def test_qdrant_adapter_connect_skips_create_if_exists(monkeypatch):
    fake_client = MagicMock()
    fake_client.collection_exists.return_value = True
    monkeypatch.setattr(qdrant_module, "QdrantClient", MagicMock(return_value=fake_client))

    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.connect()

    fake_client.create_collection.assert_not_called()


def test_qdrant_adapter_reset_skips_delete_when_not_exists():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.client.collection_exists.return_value = False
    adapter.collection_name = "capstone_docs"

    adapter.reset()

    adapter.client.delete_collection.assert_not_called()


def test_qdrant_adapter_reset_deletes_when_exists():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    # First check (inside reset itself) -> True, triggers delete.
    # Second check (inside _get_or_create_collection afterward) -> False,
    # triggers recreate.
    adapter.client.collection_exists.side_effect = [True, False]
    adapter.collection_name = "capstone_docs"

    adapter.reset()

    adapter.client.delete_collection.assert_called_once_with("capstone_docs")


def test_qdrant_adapter_empty_chunks_upsert_is_noop():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    assert adapter.upsert([]) == 0
    adapter.client.upsert.assert_not_called()


def test_qdrant_adapter_upsert_hashes_chunk_id_to_point_id():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    n = adapter.upsert(make_chunks())

    assert n == 2
    call_kwargs = adapter.client.upsert.call_args.kwargs
    assert call_kwargs["collection_name"] == "capstone_docs"
    points = call_kwargs["points"]
    assert len(points) == 2
    assert points[0].id == qdrant_module._stable_point_id("src.md::aaa1")
    assert points[0].payload["chunk_id"] == "src.md::aaa1"
    assert points[0].payload["text"] == "hello"
    assert points[0].payload["source"] == "src.md"


def test_qdrant_adapter_upsert_idempotent_point_ids_across_upserts():
    """Re-indexing the same chunk twice sends the same point ID both
    times — content-hash chunk IDs hash to the same point ID, so this
    overwrites rather than duplicating."""
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    chunks = [
        Chunk(id="a.md::same1", text="same content", source_id="a.md", chunk_index=0, metadata={})
    ]

    adapter.upsert(chunks)
    ids_first_run = [p.id for p in adapter.client.upsert.call_args.kwargs["points"]]

    adapter.upsert(chunks)
    ids_second_run = [p.id for p in adapter.client.upsert.call_args.kwargs["points"]]

    assert ids_first_run == ids_second_run


def test_qdrant_adapter_query_uses_query_points_and_returns_chroma_shaped_dict():
    """Also acts as a regression test for the qdrant-client 1.19.0 API
    change — .search() was removed in favor of .query_points()."""
    fake_point = MagicMock()
    fake_point.payload = {"text": "result text", "source": "a.md", "chunk_index": 0}
    fake_point.score = 0.8

    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.client.query_points.return_value.points = [fake_point]
    adapter.collection_name = "capstone_docs"

    result = adapter.query("test query", k=1)

    adapter.client.query_points.assert_called_once()
    assert result["documents"][0] == ["result text"]
    assert result["metadatas"][0][0]["source"] == "a.md"
    assert result["distances"][0][0] == 1 - 0.8


def test_qdrant_adapter_query_doc_type_raises_not_implemented():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="Chroma-only"):
        adapter.query("test query", k=1, doc_type="primary")

    # doc_type=None (the default) must NOT raise — existing callers unaffected
    adapter.client.query_points.return_value.points = []
    adapter.query("test query", k=1)  # no exception


def test_qdrant_adapter_get_ids_for_source_uses_chunk_id_payload():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    fake_point = MagicMock(payload={"chunk_id": "src.md::aaa1"})
    adapter.client.scroll.return_value = ([fake_point], None)

    ids = adapter.get_ids_for_source("src.md")

    assert ids == {"src.md::aaa1"}


def test_qdrant_adapter_delete_converts_chunk_ids_to_point_ids():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    n = adapter.delete({"src.md::aaa1"})

    assert n == 1
    _, kwargs = adapter.client.delete.call_args
    assert kwargs["points_selector"] == [qdrant_module._stable_point_id("src.md::aaa1")]


def test_qdrant_adapter_connection_failure_propagates(monkeypatch):
    monkeypatch.setattr(
        qdrant_module, "QdrantClient", MagicMock(side_effect=ConnectionError("Qdrant unreachable"))
    )

    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())

    with pytest.raises(ConnectionError):
        adapter.connect()


# --- PgvectorAdapter ---


def test_pgvector_adapter_connect_creates_table(monkeypatch):
    fake_conn = MagicMock()
    fake_cursor = MagicMock()
    fake_conn.cursor.return_value.__enter__.return_value = fake_cursor
    monkeypatch.setattr(pgvector_module.psycopg2, "connect", MagicMock(return_value=fake_conn))

    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.connect()

    assert adapter.conn is fake_conn
    assert adapter.table_name == pgvector_module.DEFAULT_TABLE
    executed_sql = " ".join(str(call) for call in fake_cursor.execute.call_args_list)
    assert "CREATE EXTENSION IF NOT EXISTS vector" in executed_sql
    assert f"CREATE TABLE IF NOT EXISTS {pgvector_module.DEFAULT_TABLE}" in executed_sql
    fake_conn.commit.assert_called_once()


def test_pgvector_adapter_reset_drops_and_recreates():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    adapter.table_name = "capstone_docs"

    adapter.reset()

    adapter.conn.cursor.assert_called()
    adapter.conn.commit.assert_called()


def test_pgvector_adapter_upsert_executes_insert_per_chunk():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    fake_cursor = MagicMock()
    adapter.conn.cursor.return_value.__enter__.return_value = fake_cursor
    adapter.table_name = "capstone_docs"

    n = adapter.upsert(make_chunks())

    assert n == 2
    assert fake_cursor.execute.call_count == 2


def test_pgvector_adapter_upsert_uses_on_conflict_for_idempotency():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    fake_cursor = MagicMock()
    adapter.conn.cursor.return_value.__enter__.return_value = fake_cursor
    adapter.table_name = "capstone_docs"

    adapter.upsert(make_chunks())

    executed_sql = str(fake_cursor.execute.call_args_list[0])
    assert "ON CONFLICT" in executed_sql


def test_pgvector_adapter_chunk_id_idempotent_across_upserts():
    """Re-indexing the same chunk twice sends the same chunk_id
    (primary key) both times — content-hash IDs make this an overwrite
    via ON CONFLICT, not a duplicate row. Confirms the Chunk.id passed
    into the SQL params doesn't drift between identical upserts."""
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    fake_cursor = MagicMock()
    adapter.conn.cursor.return_value.__enter__.return_value = fake_cursor
    adapter.table_name = "capstone_docs"

    chunks = [
        Chunk(id="a.md::same1", text="same content", source_id="a.md", chunk_index=0, metadata={})
    ]

    adapter.upsert(chunks)
    chunk_id_first_run = fake_cursor.execute.call_args[0][1][0]

    adapter.upsert(chunks)
    chunk_id_second_run = fake_cursor.execute.call_args[0][1][0]

    assert chunk_id_first_run == chunk_id_second_run == "a.md::same1"


def test_pgvector_adapter_query_uses_cosine_distance_operator():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    fake_cursor = MagicMock()
    adapter.conn.cursor.return_value.__enter__.return_value = fake_cursor
    fake_cursor.fetchall.return_value = [("result text", "a.md", 0, 0.2)]
    adapter.table_name = "capstone_docs"

    result = adapter.query("test query", k=3)

    executed_sql = str(fake_cursor.execute.call_args[0][0])
    assert "<=>" in executed_sql
    assert result["documents"][0] == ["result text"]
    assert result["distances"][0][0] == 0.2


def test_pgvector_adapter_query_doc_type_raises_not_implemented():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    fake_cursor = MagicMock()
    adapter.conn.cursor.return_value.__enter__.return_value = fake_cursor
    adapter.table_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="Chroma-only"):
        adapter.query("test query", k=3, doc_type="primary")

    # doc_type=None (the default) must NOT raise — existing callers unaffected
    fake_cursor.fetchall.return_value = []
    adapter.query("test query", k=3)  # no exception


def test_pgvector_adapter_get_ids_for_source():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    fake_cursor = MagicMock()
    fake_cursor.fetchall.return_value = [("src.md::aaa1",), ("src.md::bbb2",)]
    adapter.conn.cursor.return_value.__enter__.return_value = fake_cursor
    adapter.table_name = "capstone_docs"

    ids = adapter.get_ids_for_source("src.md")

    assert ids == {"src.md::aaa1", "src.md::bbb2"}


def test_pgvector_adapter_delete_empty_set_is_noop():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()

    assert adapter.delete(set()) == 0
    adapter.conn.cursor.assert_not_called()


def test_pgvector_adapter_connection_failure_propagates(monkeypatch):
    monkeypatch.setattr(
        pgvector_module.psycopg2,
        "connect",
        MagicMock(side_effect=ConnectionError("pgvector unreachable")),
    )

    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())

    with pytest.raises(ConnectionError):
        adapter.connect()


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


def test_chroma_adapter_query_doc_type_translates_to_where_clause():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.query.return_value = {"documents": [["doc"]]}

    adapter.query("test query", k=3, doc_type="primary")
    _, kwargs = adapter.collection.query.call_args
    assert kwargs["where"] == {"doc_type": "primary"}

    adapter.query("test query", k=3, doc_type="meta")
    _, kwargs = adapter.collection.query.call_args
    assert kwargs["where"] == {"doc_type": "meta"}


# --- get_all_chunks() guard tests (1.5.2/1.5.5 — hybrid search is Chroma-only) ---


def test_qdrant_adapter_get_all_chunks_raises_not_implemented():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="not implemented"):
        adapter.get_all_chunks()


def test_qdrant_adapter_get_all_chunks_with_doc_type_raises_chroma_only_message():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="Chroma-only"):
        adapter.get_all_chunks(doc_type="primary")


def test_pgvector_adapter_get_all_chunks_raises_not_implemented():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    adapter.table_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="not implemented"):
        adapter.get_all_chunks()


def test_pgvector_adapter_get_all_chunks_with_doc_type_raises_chroma_only_message():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    adapter.table_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="Chroma-only"):
        adapter.get_all_chunks(doc_type="primary")


def test_chroma_adapter_get_all_chunks_reconstructs_chunk_objects():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.get.return_value = {
        "ids": ["src.md::aaa1"],
        "documents": ["hello"],
        "metadatas": [{"source": "src.md", "chunk_index": 0, "doc_type": "primary"}],
    }

    chunks = adapter.get_all_chunks(doc_type="primary")

    adapter.collection.get.assert_called_once_with(
        include=["documents", "metadatas"], where={"doc_type": "primary"}
    )
    assert len(chunks) == 1
    assert chunks[0].id == "src.md::aaa1"
    assert chunks[0].text == "hello"
    assert chunks[0].source_id == "src.md"
    assert chunks[0].chunk_index == 0
    assert chunks[0].metadata == {"doc_type": "primary"}  # source/chunk_index popped out


def test_chroma_adapter_get_all_chunks_no_doc_type_filter_passes_none_where():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.get.return_value = {"ids": [], "documents": [], "metadatas": []}

    adapter.get_all_chunks()

    adapter.collection.get.assert_called_once_with(include=["documents", "metadatas"], where=None)


def test_chroma_adapter_count_returns_the_collection_count():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.count.return_value = 886

    assert adapter.count() == 886
    adapter.collection.count.assert_called_once_with()


def test_chroma_adapter_count_of_an_empty_collection_is_zero():
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.count.return_value = 0

    assert adapter.count() == 0


def test_qdrant_adapter_count_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        qdrant_module.QdrantAdapter(FakeEmbedder()).count()


def test_pgvector_adapter_count_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        pgvector_module.PgvectorAdapter(FakeEmbedder()).count()


# --- get_chunks_for_source() / get_chunk() / get_source_info() (2.2.4) ---


def _chroma_with_get(result):
    adapter = chroma_module.ChromaAdapter(FakeEmbedder())
    adapter.collection = MagicMock()
    adapter.collection.get.return_value = result
    return adapter


def test_chroma_adapter_get_chunks_for_source_filters_by_source_and_sorts_by_index():
    adapter = _chroma_with_get(
        {
            "ids": ["a.md::2", "a.md::0"],
            "documents": ["third", "first"],
            "metadatas": [
                {"source": "a.md", "chunk_index": 2, "doc_type": "primary"},
                {"source": "a.md", "chunk_index": 0, "doc_type": "primary"},
            ],
        }
    )

    chunks = adapter.get_chunks_for_source("a.md")

    adapter.collection.get.assert_called_once_with(
        include=["documents", "metadatas"], where={"source": "a.md"}
    )
    assert [c.chunk_index for c in chunks] == [0, 2]
    assert [c.text for c in chunks] == ["first", "third"]
    assert chunks[0].source_id == "a.md"
    assert chunks[0].metadata == {"doc_type": "primary"}


def test_chroma_adapter_get_chunks_for_source_with_index_uses_an_and_filter():
    adapter = _chroma_with_get(
        {
            "ids": ["a.md::1"],
            "documents": ["second"],
            "metadatas": [{"source": "a.md", "chunk_index": 1, "doc_type": "meta"}],
        }
    )

    chunks = adapter.get_chunks_for_source("a.md", 1)

    adapter.collection.get.assert_called_once_with(
        include=["documents", "metadatas"],
        where={"$and": [{"source": "a.md"}, {"chunk_index": 1}]},
    )
    assert [c.id for c in chunks] == ["a.md::1"]


def test_chroma_adapter_get_chunks_for_source_index_zero_is_still_a_filter():
    adapter = _chroma_with_get({"ids": [], "documents": [], "metadatas": []})

    adapter.get_chunks_for_source("a.md", 0)

    adapter.collection.get.assert_called_once_with(
        include=["documents", "metadatas"],
        where={"$and": [{"source": "a.md"}, {"chunk_index": 0}]},
    )


def test_chroma_adapter_get_chunks_for_source_unknown_source_returns_empty_list():
    adapter = _chroma_with_get({"ids": [], "documents": [], "metadatas": []})

    assert adapter.get_chunks_for_source("nope.md") == []


def test_chroma_adapter_get_chunk_returns_the_chunk_for_an_id():
    adapter = _chroma_with_get(
        {
            "ids": ["a.md::1"],
            "documents": ["second"],
            "metadatas": [{"source": "a.md", "chunk_index": 1, "doc_type": "primary"}],
        }
    )

    chunk = adapter.get_chunk("a.md::1")

    adapter.collection.get.assert_called_once_with(
        ids=["a.md::1"], include=["documents", "metadatas"]
    )
    assert isinstance(chunk, Chunk)
    assert (chunk.id, chunk.text, chunk.source_id, chunk.chunk_index) == (
        "a.md::1",
        "second",
        "a.md",
        1,
    )
    assert chunk.metadata == {"doc_type": "primary"}


def test_chroma_adapter_get_chunk_unknown_id_returns_none():
    adapter = _chroma_with_get({"ids": [], "documents": [], "metadatas": []})

    assert adapter.get_chunk("nope") is None


def test_chroma_adapter_get_source_info_counts_chunks_and_reads_doc_type():
    adapter = _chroma_with_get(
        {
            "ids": ["a.md::0", "a.md::1"],
            "metadatas": [
                {"source": "a.md", "chunk_index": 0, "doc_type": "meta"},
                {"source": "a.md", "chunk_index": 1, "doc_type": "meta"},
            ],
        }
    )

    info = adapter.get_source_info("a.md")

    adapter.collection.get.assert_called_once_with(include=["metadatas"], where={"source": "a.md"})
    assert info == {"source": "a.md", "doc_type": "meta", "chunk_count": 2}


def test_chroma_adapter_get_source_info_unknown_source_returns_none():
    adapter = _chroma_with_get({"ids": [], "metadatas": []})

    assert adapter.get_source_info("nope.md") is None


def test_chroma_adapter_get_source_info_without_doc_type_metadata_gives_none():
    adapter = _chroma_with_get(
        {"ids": ["a.md::0"], "metadatas": [{"source": "a.md", "chunk_index": 0}]}
    )

    assert adapter.get_source_info("a.md") == {
        "source": "a.md",
        "doc_type": None,
        "chunk_count": 1,
    }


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


# --- get_all_sources_info() (2.2.4) ---


def test_chroma_adapter_get_all_sources_info_groups_by_source_and_sorts_by_name():
    adapter = _chroma_with_get(
        {
            "ids": ["b.md::1", "a.md::0", "b.md::0", "notes.md::0"],
            "metadatas": [
                {"source": "b.md", "chunk_index": 1, "doc_type": "primary"},
                {"source": "a.md", "chunk_index": 0, "doc_type": "primary"},
                {"source": "b.md", "chunk_index": 0, "doc_type": "primary"},
                {"source": "notes.md", "chunk_index": 0, "doc_type": "meta"},
            ],
        }
    )

    result = adapter.get_all_sources_info()

    adapter.collection.get.assert_called_once_with(include=["metadatas"], where=None)
    assert result == [
        {"source": "a.md", "doc_type": "primary", "chunk_count": 1},
        {"source": "b.md", "doc_type": "primary", "chunk_count": 2},
        {"source": "notes.md", "doc_type": "meta", "chunk_count": 1},
    ]


def test_chroma_adapter_get_all_sources_info_with_doc_type_passes_the_filter():
    adapter = _chroma_with_get(
        {
            "ids": ["notes.md::0"],
            "metadatas": [{"source": "notes.md", "chunk_index": 0, "doc_type": "meta"}],
        }
    )

    result = adapter.get_all_sources_info("meta")

    adapter.collection.get.assert_called_once_with(
        include=["metadatas"], where={"doc_type": "meta"}
    )
    assert result == [{"source": "notes.md", "doc_type": "meta", "chunk_count": 1}]


def test_chroma_adapter_get_all_sources_info_of_an_empty_collection_is_an_empty_list():
    adapter = _chroma_with_get({"ids": [], "metadatas": []})

    assert adapter.get_all_sources_info() == []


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
