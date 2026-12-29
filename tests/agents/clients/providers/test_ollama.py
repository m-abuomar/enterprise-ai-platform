"""Tests for src/eai/agents/clients/providers/ollama.py."""

from eai.agents.clients.providers.ollama import OllamaAgentClient
from eai.settings import AppConfig


def test_builds_a_client_for_the_model_and_host(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://ollama-host:11434")

    client = OllamaAgentClient().build(AppConfig(), "a-model")

    assert type(client).__name__ == "OllamaChatClient"
    assert client.model == "a-model"
    assert str(client.client._client.base_url).startswith("http://ollama-host:11434")


def test_has_no_output_limit():
    assert OllamaAgentClient().output_limit(AppConfig()) is None
