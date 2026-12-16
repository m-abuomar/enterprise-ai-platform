"""Tests for src/eai/embeddings/base.py and src/eai/embeddings/providers/.

Providers are mocked at the underlying library boundary
(SentenceTransformer, ollama.Client) — these are meant to stay fast
unit tests, not integration tests that load real models or hit a
live Ollama server (that's what test_retrieval_quality.py and the
manual verifications in notes/embeddings-chunking-overview.md are for).
"""

from unittest.mock import MagicMock

import pytest

import eai.embeddings.providers  # noqa: F401 — registers embedding providers
from eai.embeddings import base as embeddings_module
from eai.embeddings.base import (
    EmbeddingProvider,
    get_embedding_provider,
)
from eai.embeddings.providers import ollama as ollama_module
from eai.embeddings.providers import sentence_transformers as st_module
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


# --- SentenceTransformerEmbeddings (mocked model) ---


def test_sentence_transformer_embeddings_shape(monkeypatch):
    fake_model = MagicMock()
    fake_model.encode.return_value.tolist.return_value = [[0.0] * 384, [0.0] * 384]
    fake_model.get_embedding_dimension.return_value = 384
    monkeypatch.setattr(st_module, "SentenceTransformer", MagicMock(return_value=fake_model))

    provider = st_module.SentenceTransformerEmbeddings()
    result = provider.embed(["a", "b"])

    assert len(result) == 2
    assert len(result[0]) == 384
    assert provider.dimension == 384


def test_sentence_transformer_embeddings_wraps_failure(monkeypatch):
    fake_model = MagicMock()
    fake_model.encode.side_effect = RuntimeError("model crashed")
    fake_model.get_embedding_dimension.return_value = 384
    monkeypatch.setattr(st_module, "SentenceTransformer", MagicMock(return_value=fake_model))

    provider = st_module.SentenceTransformerEmbeddings()

    with pytest.raises(RuntimeError, match="sentence_transformers embedding call failed"):
        provider.embed(["a"])


# --- OllamaEmbeddings (mocked client) ---


def test_ollama_embeddings_uses_batch_endpoint(monkeypatch):
    fake_client = MagicMock()
    fake_client.embed.return_value = {"embeddings": [[0.0] * 768, [0.0] * 768]}
    monkeypatch.setattr(ollama_module.ollama, "Client", MagicMock(return_value=fake_client))

    provider = ollama_module.OllamaEmbeddings(host="http://fake-host:11434")
    result = provider.embed(["a", "b"])

    assert len(result) == 2
    assert len(result[0]) == 768
    # Confirms a SINGLE batched call, not one call per text (the
    # loop-based workaround this replaced in 1.2.4)
    fake_client.embed.assert_called_once_with(model="nomic-embed-text", input=["a", "b"])


def test_ollama_embeddings_dimension_for_known_model():
    """nomic-embed-text's dimension is a known constant — shouldn't
    need to probe the server for it."""
    provider = ollama_module.OllamaEmbeddings(host="http://fake-host:11434")
    assert provider.dimension == 768


def test_ollama_embeddings_probes_dimension_for_unknown_model(monkeypatch):
    fake_client = MagicMock()
    fake_client.embed.return_value = {"embeddings": [[0.0] * 512]}
    monkeypatch.setattr(ollama_module.ollama, "Client", MagicMock(return_value=fake_client))

    provider = ollama_module.OllamaEmbeddings(
        model_name="some-other-model", host="http://fake-host:11434"
    )

    assert provider.dimension == 512
    fake_client.embed.assert_called_once_with(model="some-other-model", input="probe")


def test_ollama_embeddings_wraps_failure(monkeypatch):
    fake_client = MagicMock()
    fake_client.embed.side_effect = ConnectionError("Ollama unreachable")
    monkeypatch.setattr(ollama_module.ollama, "Client", MagicMock(return_value=fake_client))

    provider = ollama_module.OllamaEmbeddings(host="http://fake-host:11434")

    with pytest.raises(RuntimeError, match="Ollama embedding call failed"):
        provider.embed(["a"])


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


def test_get_embedding_provider_from_config_none_loads_app_config(monkeypatch):
    """config=None must trigger AppConfig.load() rather than silently
    using bare defaults some other way — this is the path every real
    call site (rag/pipeline.py etc.) relies on when it doesn't pass
    an explicit config."""
    sentinel_config = AppConfig(
        embedding=EmbeddingConfig(provider="ollama", model_name="sentinel-model")
    )
    fake_load = MagicMock(return_value=sentinel_config)
    monkeypatch.setattr(AppConfig, "load", fake_load)

    captured = {}

    def fake_get_embedding_provider(name, **kwargs):
        captured["name"] = name
        captured["kwargs"] = kwargs
        return MagicMock()

    monkeypatch.setattr(embeddings_module, "get_embedding_provider", fake_get_embedding_provider)

    embeddings_module.get_embedding_provider_from_config(config=None)

    fake_load.assert_called_once()
    assert captured["name"] == "ollama"
    assert captured["kwargs"]["model_name"] == "sentinel-model"
