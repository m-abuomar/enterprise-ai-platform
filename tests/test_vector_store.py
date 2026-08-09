"""Tests for src/vector_store.py."""

from unittest.mock import MagicMock

from langchain_core.documents import Document

from src.vector_store import _chunk_id, query, upsert_chunks


def test_chunk_id_deterministic():
    """Same source + index always produces the same ID."""
    id1 = _chunk_id("notes/foo.md", 0)
    id2 = _chunk_id("notes/foo.md", 0)
    assert id1 == id2


def test_chunk_id_differs_by_index():
    id1 = _chunk_id("notes/foo.md", 0)
    id2 = _chunk_id("notes/foo.md", 1)
    assert id1 != id2


def test_chunk_id_differs_by_source():
    id1 = _chunk_id("notes/foo.md", 0)
    id2 = _chunk_id("notes/bar.md", 0)
    assert id1 != id2


def test_upsert_chunks_empty_list_returns_zero():
    mock_collection = MagicMock()
    result = upsert_chunks(mock_collection, [])
    assert result == 0
    mock_collection.upsert.assert_not_called()


def test_upsert_chunks_calls_upsert_with_expected_shape(monkeypatch):
    import numpy as np

    from src import vector_store

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store, "get_embedding_model", lambda: FakeModel())

    mock_collection = MagicMock()
    chunks = [
        Document(page_content="chunk one", metadata={"source": "a.md"}),
        Document(page_content="chunk two", metadata={"source": "a.md"}),
    ]

    result = upsert_chunks(mock_collection, chunks)

    assert result == 2
    mock_collection.upsert.assert_called_once()
    call_kwargs = mock_collection.upsert.call_args.kwargs
    assert len(call_kwargs["ids"]) == 2
    assert len(call_kwargs["embeddings"]) == 2
    assert call_kwargs["documents"] == ["chunk one", "chunk two"]
    assert call_kwargs["metadatas"][0]["source"] == "a.md"


def test_upsert_chunks_idempotent_ids(monkeypatch):
    """Re-indexing the same chunks produces the same IDs (overwrite, not duplicate)."""
    import numpy as np

    from src import vector_store

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store, "get_embedding_model", lambda: FakeModel())

    mock_collection = MagicMock()
    chunks = [Document(page_content="same content", metadata={"source": "a.md"})]

    upsert_chunks(mock_collection, chunks)
    ids_first_run = mock_collection.upsert.call_args.kwargs["ids"]

    upsert_chunks(mock_collection, chunks)
    ids_second_run = mock_collection.upsert.call_args.kwargs["ids"]

    assert ids_first_run == ids_second_run


def test_query_calls_collection_query_with_embedding(monkeypatch):
    import numpy as np

    from src import vector_store

    class FakeModel:
        def encode(self, texts):
            return np.zeros((len(texts), 384))

    monkeypatch.setattr(vector_store, "get_embedding_model", lambda: FakeModel())

    mock_collection = MagicMock()
    mock_collection.query.return_value = {"documents": [["result"]]}

    result = query(mock_collection, "test query", k=5)

    mock_collection.query.assert_called_once()
    call_kwargs = mock_collection.query.call_args.kwargs
    assert call_kwargs["n_results"] == 5
    assert result == {"documents": [["result"]]}
