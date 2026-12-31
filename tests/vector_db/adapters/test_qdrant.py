"""Tests for src/eai/vector_db/adapters/qdrant.py, mocked at the client library boundary."""

from unittest.mock import MagicMock

import pytest

from eai.chunking.chunk import Chunk
from eai.vector_db.adapters import qdrant as qdrant_module
from tests.vector_db.vector_db_helpers import FakeEmbedder, make_chunks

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


# --- get_all_chunks() guard tests (1.5.2/1.5.5 — hybrid search is Chroma-only) ---


def test_qdrant_adapter_get_all_chunks_raises_not_implemented():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="not implemented"):
        adapter.get_all_chunks()


def test_qdrant_adapter_count_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        qdrant_module.QdrantAdapter(FakeEmbedder()).count()
