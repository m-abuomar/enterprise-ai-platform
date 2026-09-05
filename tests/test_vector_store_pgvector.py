"""Tests for src/vector_store_pgvector.py."""

from unittest.mock import MagicMock

from langchain_core.documents import Document

from src.vector_store_pgvector import get_or_create_collection, query, upsert_chunks


def test_get_or_create_collection_creates_extension_and_table():
    mock_conn = MagicMock()
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value

    name = get_or_create_collection(mock_conn, name="test_table")

    assert name == "test_table"
    executed_sql = " ".join(str(call) for call in mock_cursor.execute.call_args_list)
    assert "CREATE EXTENSION IF NOT EXISTS vector" in executed_sql
    assert "CREATE TABLE IF NOT EXISTS test_table" in executed_sql
    mock_conn.commit.assert_called_once()


def test_upsert_chunks_empty_list_returns_zero():
    mock_conn = MagicMock()
    result = upsert_chunks("test_table", [], conn=mock_conn)
    assert result == 0


def test_upsert_chunks_uses_on_conflict_for_idempotency(monkeypatch):
    import numpy as np

    from src import vector_store_pgvector

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store_pgvector, "get_embedding_model", lambda: FakeModel())

    mock_conn = MagicMock()
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
    chunks = [Document(page_content="chunk one", metadata={"source": "a.md"})]

    result = upsert_chunks("test_table", chunks, conn=mock_conn)

    assert result == 1
    mock_cursor.execute.assert_called_once()
    executed_sql = str(mock_cursor.execute.call_args[0][0])
    assert "ON CONFLICT" in executed_sql
    mock_conn.commit.assert_called_once()


def test_upsert_chunks_idempotent_chunk_ids(monkeypatch):
    """Re-indexing the same chunks produces the same chunk_id (overwrite via
    ON CONFLICT, not duplicate rows)."""
    import numpy as np

    from src import vector_store_pgvector

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store_pgvector, "get_embedding_model", lambda: FakeModel())

    mock_conn = MagicMock()
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
    chunks = [Document(page_content="same content", metadata={"source": "a.md"})]

    upsert_chunks("test_table", chunks, conn=mock_conn)
    chunk_id_first_run = mock_cursor.execute.call_args[0][1][0]

    upsert_chunks("test_table", chunks, conn=mock_conn)
    chunk_id_second_run = mock_cursor.execute.call_args[0][1][0]

    assert chunk_id_first_run == chunk_id_second_run


def test_query_uses_cosine_distance_operator(monkeypatch):
    import numpy as np

    from src import vector_store_pgvector

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store_pgvector, "get_embedding_model", lambda: FakeModel())

    mock_conn = MagicMock()
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
    mock_cursor.fetchall.return_value = [("result text", "a.md", 0, 0.2)]

    result = query("test_table", "test query", k=3, conn=mock_conn)

    executed_sql = str(mock_cursor.execute.call_args[0][0])
    assert "<=>" in executed_sql
    assert result["documents"][0] == ["result text"]
    assert result["distances"][0][0] == 0.2
