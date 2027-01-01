"""Tests for src/eai/chunking/strategies/semantic.py."""

from eai.chunking.base import (
    get_chunking_strategy,
)
from eai.chunking.strategies.semantic import _EmbedderAdapter
from eai.embeddings.base import EmbeddingProvider


class FakeSentenceEmbedder(EmbeddingProvider):
    """Deterministic fake: embeds each sentence as a vector keyed on
    its first word, so similarity is controllable in test fixtures
    rather than depending on a real model."""

    name = "fake"

    @property
    def dimension(self) -> int:
        return 2

    def embed(self, texts):
        return [[hash(t.split()[0]) % 100, 0.0] for t in texts]


def test_semantic_strategy_registered_under_name():
    strategy = get_chunking_strategy(
        "semantic", embedder=FakeSentenceEmbedder(), breakpoint_threshold_amount=50
    )
    assert strategy.name == "semantic"


def test_semantic_strategy_empty_text_returns_no_chunks():
    strategy = get_chunking_strategy("semantic", embedder=FakeSentenceEmbedder())
    assert strategy.chunk(text="", source_id="x.md") == []
    assert strategy.chunk(text="   ", source_id="x.md") == []


def test_semantic_strategy_single_sentence_returns_one_chunk():
    strategy = get_chunking_strategy("semantic", embedder=FakeSentenceEmbedder())
    chunks = strategy.chunk(text="Just one sentence here.", source_id="x.md")
    assert len(chunks) == 1
    assert chunks[0].text == "Just one sentence here."


def test_semantic_strategy_produces_chunk_objects_with_metadata():
    strategy = get_chunking_strategy("semantic", embedder=FakeSentenceEmbedder())
    chunks = strategy.chunk(
        text="First sentence. Second sentence.",
        source_id="x.md",
        metadata={"doc_type": "primary"},
    )
    assert all(c.source_id == "x.md" for c in chunks)
    assert all(c.metadata.get("doc_type") == "primary" for c in chunks)
    assert all(c.metadata.get("strategy") == "semantic" for c in chunks)


def test_embedder_adapter_embeds_a_query_as_one_vector():
    embedder = FakeSentenceEmbedder()

    assert _EmbedderAdapter(embedder).embed_query("alpha beta") == embedder.embed(["alpha beta"])[0]
