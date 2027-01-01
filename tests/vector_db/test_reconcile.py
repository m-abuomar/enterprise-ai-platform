"""Tests for src/eai/vector_db/reconcile.py: re-chunking a document after an edit."""

from unittest.mock import MagicMock

from eai.chunking.chunk import Chunk
from eai.vector_db.reconcile import reconcile_source_chunks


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
