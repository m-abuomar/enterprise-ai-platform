"""Tests for src/eai/embeddings/base.py.

Providers are mocked at the underlying library boundary
(SentenceTransformer, ollama.Client) — these are meant to stay fast
unit tests, not integration tests that load real models or hit a
live Ollama server (that's what test_retrieval_quality.py and the
manual verifications in notes/embeddings-chunking-overview.md are for).
"""

from unittest.mock import MagicMock

import pytest

from eai.embeddings import base as embeddings_module
from eai.embeddings.base import (
    EmbeddingProvider,
    get_embedding_provider,
)
from eai.embeddings.providers import ollama, sentence_transformers
from eai.settings import AppConfig, EmbeddingConfig

# --- EmbeddingProvider base class ---


class FakeEmbedder(EmbeddingProvider):
    """Minimal concrete subclass for testing base-class behavior in
    isolation (embed_one convenience method)."""

    name = "fake"

    @property
    def dimension(self) -> int:
        return 3

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]


def test_embed_one_delegates_to_embed():
    embedder = FakeEmbedder()
    result = embedder.embed_one("some text")
    assert result == [0.1, 0.2, 0.3]


# --- Registry ---


def test_get_embedding_provider_unknown_name_raises():
    with pytest.raises(ValueError, match="Unknown embedding provider"):
        get_embedding_provider("nonexistent_provider")


# --- get_embedding_provider_from_config: a regression test for the 1.2.4 bug where
# provider=ollama got the sentence_transformers default model. Each provider's own default
# applies now. The model libraries are faked, so no model is loaded. ---


def from_config(provider, model_name=None):
    config = AppConfig(embedding=EmbeddingConfig(provider=provider, model_name=model_name))
    return embeddings_module.get_embedding_provider_from_config(config)


def test_the_default_config_builds_sentence_transformers_with_its_default_model(monkeypatch):
    monkeypatch.setattr(sentence_transformers, "SentenceTransformer", MagicMock())

    provider = from_config("sentence_transformers")

    assert isinstance(provider, sentence_transformers.SentenceTransformerEmbeddings)
    assert provider.model_name == "all-MiniLM-L6-v2"


def test_ollama_without_a_model_name_gets_its_own_default(monkeypatch):
    monkeypatch.setattr(ollama.ollama, "Client", MagicMock())

    assert from_config("ollama").model_name == "nomic-embed-text"


def test_a_configured_model_name_overrides_the_default(monkeypatch):
    monkeypatch.setattr(ollama.ollama, "Client", MagicMock())

    assert from_config("ollama", "mxbai-embed-large").model_name == "mxbai-embed-large"


def test_get_embedding_provider_from_config_requires_the_config():
    """The config is a required argument (2.5.7): calling without one is a TypeError, and
    AppConfig.load() is not reached from here."""
    with pytest.raises(TypeError):
        embeddings_module.get_embedding_provider_from_config()
