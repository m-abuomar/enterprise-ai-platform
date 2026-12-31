"""Tests for src/eai/vector_db/adapters/chroma.py, mocked at the client library boundary."""

from unittest.mock import MagicMock

import pytest

from eai.chunking.chunk import Chunk
from eai.vector_db.adapters import chroma as chroma_module
from eai.vector_db.adapters import pgvector as pgvector_module
from eai.vector_db.adapters import qdrant as qdrant_module
from tests.vector_db.vector_db_helpers import FakeEmbedder, make_chunks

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


def test_qdrant_adapter_get_all_chunks_with_doc_type_raises_chroma_only_message():
    adapter = qdrant_module.QdrantAdapter(FakeEmbedder())
    adapter.client = MagicMock()
    adapter.collection_name = "capstone_docs"

    with pytest.raises(NotImplementedError, match="Chroma-only"):
        adapter.get_all_chunks(doc_type="primary")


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


def test_chroma_query_at_the_limit_reaches_the_collection():
    embedder = MagicMock()
    embedder.embed.return_value = [[0.1, 0.2]]
    adapter = chroma_module.ChromaAdapter(embedder)
    adapter.collection = MagicMock()

    adapter.query("question", k=50)

    adapter.collection.query.assert_called_once_with(
        query_embeddings=[[0.1, 0.2]], n_results=50, where=None
    )
