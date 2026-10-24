"""Tests for eai/retrieval/reranking.py. Uses a real small cross-encoder model
(CPU-viable per 1.5.2's feasibility finding) rather than mocking
CrossEncoder — mocking would only test that rerank() calls .predict(),
not that the lazy-import/scoring/sort logic actually works end-to-end.
Marked slow since it downloads/runs a real model."""

import pytest

from eai.chunking.base import Chunk
from eai.retrieval.reranking import _load_cross_encoder, rerank

pytestmark = pytest.mark.slow


def make_chunk(text, cid):
    return Chunk(id=cid, text=text, source_id="x.md", chunk_index=0, metadata={})


def test_rerank_reorders_by_relevance():
    candidates = [
        make_chunk("Bananas are a type of fruit.", cid="irrelevant"),
        make_chunk("The compute shape is VM.Standard.E2.1.Micro.", cid="relevant"),
    ]
    reranked = rerank(
        "What compute shape is used?",
        candidates,
        model_name="cross-encoder/ms-marco-MiniLM-L-6-v2",
        top_n=2,
    )
    assert reranked[0].id == "relevant"


def test_rerank_respects_top_n():
    candidates = [make_chunk(f"text {i}", cid=str(i)) for i in range(5)]
    reranked = rerank(
        "query", candidates, model_name="cross-encoder/ms-marco-MiniLM-L-6-v2", top_n=2
    )
    assert len(reranked) == 2


def test_rerank_loads_the_model_once_per_name():
    """The cross-encoder is cached, so repeated rerank() calls must not rebuild it."""
    _load_cross_encoder.cache_clear()
    candidates = [make_chunk("some text", cid="a"), make_chunk("other text", cid="b")]
    for _ in range(2):
        rerank("query", candidates, model_name="cross-encoder/ms-marco-MiniLM-L-6-v2", top_n=2)
    info = _load_cross_encoder.cache_info()
    assert info.misses == 1
    assert info.hits == 1
