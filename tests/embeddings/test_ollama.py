"""Tests for src/eai/embeddings/providers/ollama.py, with the client mocked."""

from unittest.mock import MagicMock

import pytest

from eai.embeddings.providers import ollama as ollama_module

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


def test_ollama_embeddings_client_has_the_default_timeout(monkeypatch):
    client_class = MagicMock()
    monkeypatch.setattr(ollama_module.ollama, "Client", client_class)

    ollama_module.OllamaEmbeddings(host="http://fake-host:11434")

    assert client_class.call_args.kwargs["timeout"] == 120


def test_ollama_embeddings_sends_a_large_input_in_batches(monkeypatch):
    fake_client = MagicMock()
    fake_client.embed.side_effect = lambda model, input: {"embeddings": [[t] for t in input]}
    monkeypatch.setattr(ollama_module.ollama, "Client", MagicMock(return_value=fake_client))
    texts = [str(n) for n in range(130)]

    result = ollama_module.OllamaEmbeddings(host="http://fake-host:11434").embed(texts)

    assert result == [[t] for t in texts]
    assert [len(c.kwargs["input"]) for c in fake_client.embed.call_args_list] == [64, 64, 2]
