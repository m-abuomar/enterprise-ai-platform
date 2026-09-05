"""Tests for src/vector_store_qdrant.py."""

from unittest.mock import MagicMock

from langchain_core.documents import Document

from src.vector_store_qdrant import (
    _stable_point_id,
    get_or_create_collection,
    query,
    upsert_chunks,
)


def test_stable_point_id_deterministic():
    """Same input string always produces the same point ID."""
    id1 = _stable_point_id("some_chunk_id_0")
    id2 = _stable_point_id("some_chunk_id_0")
    assert id1 == id2


def test_stable_point_id_differs_by_input():
    id1 = _stable_point_id("chunk_a_0")
    id2 = _stable_point_id("chunk_b_0")
    assert id1 != id2


def test_stable_point_id_returns_int():
    assert isinstance(_stable_point_id("chunk_a_0"), int)


def test_get_or_create_collection_creates_when_not_exists():
    mock_client = MagicMock()
    mock_client.collection_exists.return_value = False

    name = get_or_create_collection(mock_client, name="test_collection")

    mock_client.create_collection.assert_called_once()
    assert name == "test_collection"


def test_get_or_create_collection_skips_creation_when_exists():
    mock_client = MagicMock()
    mock_client.collection_exists.return_value = True

    get_or_create_collection(mock_client, name="test_collection")

    mock_client.create_collection.assert_not_called()


def test_upsert_chunks_empty_list_returns_zero():
    mock_client = MagicMock()
    result = upsert_chunks("test_collection", [], client=mock_client)
    assert result == 0
    mock_client.upsert.assert_not_called()


def test_upsert_chunks_calls_upsert_with_expected_shape(monkeypatch):
    import numpy as np

    from src import vector_store_qdrant

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store_qdrant, "get_embedding_model", lambda: FakeModel())

    mock_client = MagicMock()
    chunks = [
        Document(page_content="chunk one", metadata={"source": "a.md"}),
        Document(page_content="chunk two", metadata={"source": "a.md"}),
    ]

    result = upsert_chunks("test_collection", chunks, client=mock_client)

    assert result == 2
    mock_client.upsert.assert_called_once()
    call_kwargs = mock_client.upsert.call_args.kwargs
    assert call_kwargs["collection_name"] == "test_collection"
    points = call_kwargs["points"]
    assert len(points) == 2
    assert points[0].payload["text"] == "chunk one"
    assert points[0].payload["source"] == "a.md"


def test_upsert_chunks_idempotent_point_ids(monkeypatch):
    """Re-indexing the same chunks produces the same point IDs (overwrite, not duplicate)."""
    import numpy as np

    from src import vector_store_qdrant

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store_qdrant, "get_embedding_model", lambda: FakeModel())

    mock_client = MagicMock()
    chunks = [Document(page_content="same content", metadata={"source": "a.md"})]

    upsert_chunks("test_collection", chunks, client=mock_client)
    ids_first_run = [p.id for p in mock_client.upsert.call_args.kwargs["points"]]

    upsert_chunks("test_collection", chunks, client=mock_client)
    ids_second_run = [p.id for p in mock_client.upsert.call_args.kwargs["points"]]

    assert ids_first_run == ids_second_run


def test_query_uses_query_points_and_returns_chroma_shaped_dict(monkeypatch):
    """Also acts as a regression test for the qdrant-client 1.19.0 API
    change — .search() was removed in favor of .query_points()."""
    import numpy as np

    from src import vector_store_qdrant

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store_qdrant, "get_embedding_model", lambda: FakeModel())

    fake_point = MagicMock()
    fake_point.payload = {"text": "result text", "source": "a.md", "chunk_index": 0}
    fake_point.score = 0.8

    mock_client = MagicMock()
    mock_client.query_points.return_value.points = [fake_point]

    result = query("test_collection", "test query", k=1, client=mock_client)

    mock_client.query_points.assert_called_once()
    assert result["documents"][0] == ["result text"]
    assert result["metadatas"][0][0]["source"] == "a.md"
    assert result["distances"][0][0] == 1 - 0.8
