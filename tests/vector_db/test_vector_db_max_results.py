"""max_results on the vector DB adapters: default, constructor, query cap, forwarding (2.2.3)."""

from unittest.mock import MagicMock

import pytest

import eai.vector_db.adapters  # noqa: F401 - registers all three adapters
from eai.vector_db.adapters import chroma as chroma_module
from eai.vector_db.base import get_adapter, get_all_adapters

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


def test_chroma_query_at_the_limit_reaches_the_collection():
    embedder = MagicMock()
    embedder.embed.return_value = [[0.1, 0.2]]
    adapter = chroma_module.ChromaAdapter(embedder)
    adapter.collection = MagicMock()

    adapter.query("question", k=50)

    adapter.collection.query.assert_called_once_with(
        query_embeddings=[[0.1, 0.2]], n_results=50, where=None
    )
