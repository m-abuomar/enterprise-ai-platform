"""Tests for src/eai/vector_db/adapters/pgvector.py, mocked at the client library boundary."""

from unittest.mock import MagicMock

import pytest

from eai.chunking.chunk import Chunk
from eai.vector_db.adapters import pgvector as pgvector_module
from tests.vector_db.vector_db_helpers import FakeEmbedder, make_chunks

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


def test_pgvector_adapter_get_all_chunks_raises_not_implemented():
    adapter = pgvector_module.PgvectorAdapter(FakeEmbedder())
    adapter.conn = MagicMock()
    adapter.table_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="not implemented"):
        adapter.get_all_chunks()


def test_pgvector_adapter_count_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        pgvector_module.PgvectorAdapter(FakeEmbedder()).count()
