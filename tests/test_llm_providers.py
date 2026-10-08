# tests/test_llm_providers.py
from unittest.mock import MagicMock

import pytest

from eai.llm_providers import get_llm_provider, get_llm_provider_from_config
from eai.settings import AppConfig, LLMConfig


def test_get_llm_provider_unknown_raises():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm_provider("nonexistent")


def test_ollama_provider_generate(monkeypatch):
    import eai.generation_providers.ollama as ollama_provider_module

    fake_chat_response = {"message": {"content": "mocked answer"}}
    fake_client = MagicMock()
    fake_client.chat.return_value = fake_chat_response

    monkeypatch.setattr(
        ollama_provider_module.ollama, "Client", MagicMock(return_value=fake_client)
    )

    provider = get_llm_provider("ollama", model="llama3.2")
    assert provider.generate("test prompt") == "mocked answer"


def _patch_ollama_client(monkeypatch):
    import eai.generation_providers.ollama as ollama_provider_module

    fake_client = MagicMock()
    fake_client.chat.return_value = {"message": {"content": "ok"}}
    monkeypatch.setattr(
        ollama_provider_module.ollama, "Client", MagicMock(return_value=fake_client)
    )
    return fake_client


def test_ollama_provider_keep_alive_defaults_to_unload(monkeypatch):
    fake_client = _patch_ollama_client(monkeypatch)

    get_llm_provider("ollama", model="llama3.2").generate("prompt")

    assert fake_client.chat.call_args.kwargs["keep_alive"] == 0
    assert LLMConfig().keep_alive == 0


def test_ollama_provider_passes_keep_alive_to_client(monkeypatch):
    fake_client = _patch_ollama_client(monkeypatch)

    get_llm_provider("ollama", model="llama3.2", keep_alive="10m").generate("prompt")

    assert fake_client.chat.call_args.kwargs["keep_alive"] == "10m"


def test_llm_config_keep_alive_reaches_provider(monkeypatch):
    _patch_ollama_client(monkeypatch)
    config = AppConfig.load()
    config.llm.keep_alive = "10m"

    provider = get_llm_provider_from_config(config)

    assert provider.keep_alive == "10m"
