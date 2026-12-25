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


# --- get_embedding_provider_from_config — regression test for the
# 1.2.4 dead-config bug (EMBEDDING_MODEL_NAME was provider-agnostic
# with a sentence_transformers-only default). As of 1.2.6 this
# resolution reads AppConfig (config.yml) instead of env vars — see
# src/eai/settings/. Mocks the factory itself so this tests the
# RESOLUTION logic (which provider name + which default model name
# get picked), not real provider construction. ---


def test_get_embedding_provider_from_config_defaults_to_sentence_transformers(monkeypatch):
    captured = {}

    def fake_get_embedding_provider(name, **kwargs):
        captured["name"] = name
        captured["kwargs"] = kwargs
        return MagicMock()

    monkeypatch.setattr(embeddings_module, "get_embedding_provider", fake_get_embedding_provider)

    config = AppConfig(embedding=EmbeddingConfig(provider="sentence_transformers", model_name=None))
    embeddings_module.get_embedding_provider_from_config(config)

    assert captured["name"] == "sentence_transformers"
    assert captured["kwargs"]["model_name"] == "all-MiniLM-L6-v2"


def test_get_embedding_provider_from_config_picks_correct_default_for_ollama(monkeypatch):
    """This is the actual bug found in 1.2.4: selecting provider=ollama
    without an explicit model_name must resolve to nomic-embed-text,
    NOT the sentence_transformers default (all-MiniLM-L6-v2) that
    every call site used to hardcode."""
    captured = {}

    def fake_get_embedding_provider(name, **kwargs):
        captured["name"] = name
        captured["kwargs"] = kwargs
        return MagicMock()

    monkeypatch.setattr(embeddings_module, "get_embedding_provider", fake_get_embedding_provider)

    config = AppConfig(embedding=EmbeddingConfig(provider="ollama", model_name=None))
    embeddings_module.get_embedding_provider_from_config(config)

    assert captured["name"] == "ollama"
    assert captured["kwargs"]["model_name"] == "nomic-embed-text"


def test_get_embedding_provider_from_config_explicit_model_name_overrides_default(monkeypatch):
    captured = {}

    def fake_get_embedding_provider(name, **kwargs):
        captured["name"] = name
        captured["kwargs"] = kwargs
        return MagicMock()

    monkeypatch.setattr(embeddings_module, "get_embedding_provider", fake_get_embedding_provider)

    config = AppConfig(embedding=EmbeddingConfig(provider="ollama", model_name="mxbai-embed-large"))
    embeddings_module.get_embedding_provider_from_config(config)

    assert captured["kwargs"]["model_name"] == "mxbai-embed-large"


def test_get_embedding_provider_from_config_requires_the_config():
    """The config is a required argument (2.5.7): calling without one is a TypeError, and
    AppConfig.load() is not reached from here."""
    with pytest.raises(TypeError):
        embeddings_module.get_embedding_provider_from_config()
