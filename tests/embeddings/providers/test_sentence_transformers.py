"""Tests for src/eai/embeddings/providers/sentence_transformers.py, with the model mocked."""

from unittest.mock import MagicMock

import pytest

from eai.embeddings.providers import sentence_transformers as st_module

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
