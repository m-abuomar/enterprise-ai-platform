"""Tests for src/vector_db_adapters.py."""

from unittest.mock import MagicMock

from src.vector_db_adapters import (
    ChromaAdapter,
    PgvectorAdapter,
    QdrantAdapter,
    get_all_adapters,
)


def test_get_all_adapters_returns_all_three():
    adapters = get_all_adapters()
    names = {a.name for a in adapters}
    assert names == {"chroma", "qdrant", "pgvector"}


def test_get_all_adapters_returns_fresh_instances():
    """Two calls should return distinct objects, not shared state."""
    first_call = get_all_adapters()
    second_call = get_all_adapters()
    assert first_call[0] is not second_call[0]


# --- ChromaAdapter ---


def test_chroma_adapter_connect(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_client.return_value = "fake_client"
    mock_store.get_or_create_collection.return_value = "fake_collection"
    monkeypatch.setattr(vector_db_adapters, "chroma_store", mock_store)

    adapter = ChromaAdapter()
    adapter.connect()

    assert adapter.client == "fake_client"
    assert adapter.collection == "fake_collection"


def test_chroma_adapter_upsert_calls_underlying_function(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    monkeypatch.setattr(vector_db_adapters, "chroma_store", mock_store)

    adapter = ChromaAdapter()
    adapter.collection = "fake_collection"
    adapter.upsert(["chunk1", "chunk2"])

    mock_store.upsert_chunks.assert_called_once_with("fake_collection", ["chunk1", "chunk2"])


def test_chroma_adapter_query_calls_underlying_function(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    monkeypatch.setattr(vector_db_adapters, "chroma_store", mock_store)

    adapter = ChromaAdapter()
    adapter.collection = "fake_collection"
    adapter.query("test query", k=5)

    mock_store.query.assert_called_once_with("fake_collection", "test query", k=5)


def test_chroma_adapter_reset_deletes_and_recreates(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_or_create_collection.return_value = "new_collection"
    monkeypatch.setattr(vector_db_adapters, "chroma_store", mock_store)

    adapter = ChromaAdapter()
    adapter.client = MagicMock()
    adapter.collection = MagicMock(name="old_collection")

    adapter.reset()

    adapter.client.delete_collection.assert_called_once()
    assert adapter.collection == "new_collection"


# --- QdrantAdapter ---


def test_qdrant_adapter_connect(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_client.return_value = "fake_client"
    mock_store.get_or_create_collection.return_value = "capstone_docs"
    monkeypatch.setattr(vector_db_adapters, "qdrant_store", mock_store)

    adapter = QdrantAdapter()
    adapter.connect()

    assert adapter.client == "fake_client"
    assert adapter.collection_name == "capstone_docs"


def test_qdrant_adapter_reset_skips_delete_when_not_exists(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_or_create_collection.return_value = "capstone_docs"
    monkeypatch.setattr(vector_db_adapters, "qdrant_store", mock_store)

    adapter = QdrantAdapter()
    adapter.client = MagicMock()
    adapter.client.collection_exists.return_value = False
    adapter.collection_name = "capstone_docs"

    adapter.reset()

    adapter.client.delete_collection.assert_not_called()


def test_qdrant_adapter_reset_deletes_when_exists(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_or_create_collection.return_value = "capstone_docs"
    monkeypatch.setattr(vector_db_adapters, "qdrant_store", mock_store)

    adapter = QdrantAdapter()
    adapter.client = MagicMock()
    adapter.client.collection_exists.return_value = True
    adapter.collection_name = "capstone_docs"

    adapter.reset()

    adapter.client.delete_collection.assert_called_once_with("capstone_docs")


# --- PgvectorAdapter ---


def test_pgvector_adapter_connect(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_client.return_value = "fake_conn"
    mock_store.get_or_create_collection.return_value = "capstone_docs"
    monkeypatch.setattr(vector_db_adapters, "pgvector_store", mock_store)

    adapter = PgvectorAdapter()
    adapter.connect()

    assert adapter.conn == "fake_conn"
    assert adapter.table_name == "capstone_docs"


def test_pgvector_adapter_reset_drops_and_recreates(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_or_create_collection.return_value = "capstone_docs"
    monkeypatch.setattr(vector_db_adapters, "pgvector_store", mock_store)

    adapter = PgvectorAdapter()
    adapter.conn = MagicMock()
    adapter.table_name = "capstone_docs"

    adapter.reset()

    adapter.conn.cursor.assert_called()
    adapter.conn.commit.assert_called()


# --- Edge cases ---


def test_chroma_adapter_empty_chunks_upsert(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.upsert_chunks.return_value = 0
    monkeypatch.setattr(vector_db_adapters, "chroma_store", mock_store)

    adapter = ChromaAdapter()
    adapter.collection = "fake_collection"

    assert adapter.upsert([]) == 0


def test_qdrant_adapter_connection_failure_propagates(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_client.side_effect = ConnectionError("Qdrant unreachable")
    monkeypatch.setattr(vector_db_adapters, "qdrant_store", mock_store)

    adapter = QdrantAdapter()

    try:
        adapter.connect()
        assert False, "expected ConnectionError"
    except ConnectionError:
        pass


def test_pgvector_adapter_connection_failure_propagates(monkeypatch):
    from src import vector_db_adapters

    mock_store = MagicMock()
    mock_store.get_client.side_effect = ConnectionError("pgvector unreachable")
    monkeypatch.setattr(vector_db_adapters, "pgvector_store", mock_store)

    adapter = PgvectorAdapter()

    try:
        adapter.connect()
        assert False, "expected ConnectionError"
    except ConnectionError:
        pass
