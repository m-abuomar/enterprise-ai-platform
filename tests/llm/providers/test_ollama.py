"""Tests for src/eai/llm/providers/ollama.py, with the client mocked."""

from unittest.mock import MagicMock

from eai.llm.base import get_llm_provider, get_llm_provider_from_config
from eai.settings import AppConfig, LLMConfig


def test_ollama_provider_generate(monkeypatch):
    import eai.llm.providers.ollama as ollama_provider_module

    fake_chat_response = {"message": {"content": "mocked answer"}}
    fake_client = MagicMock()
    fake_client.chat.return_value = fake_chat_response

    monkeypatch.setattr(
        ollama_provider_module.ollama, "Client", MagicMock(return_value=fake_client)
    )

    provider = get_llm_provider("ollama", model="llama3.2")
    assert provider.generate("test prompt") == "mocked answer"


def _patch_ollama_client(monkeypatch):
    import eai.llm.providers.ollama as ollama_provider_module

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


def test_ollama_provider_passes_timeout_to_client(monkeypatch):
    import eai.llm.providers.ollama as ollama_provider_module

    client_class = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(ollama_provider_module.ollama, "Client", client_class)

    get_llm_provider("ollama", model="llama3.2", timeout=7)

    assert client_class.call_args.kwargs["timeout"] == 7


def test_llm_config_timeout_reaches_the_ollama_client(monkeypatch):
    import eai.llm.providers.ollama as ollama_provider_module

    client_class = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(ollama_provider_module.ollama, "Client", client_class)
    config = AppConfig.load()
    config.llm.provider = "ollama"
    config.llm.timeout = 33

    get_llm_provider_from_config(config)

    assert client_class.call_args.kwargs["timeout"] == 33


def test_llm_config_max_tokens_is_not_sent_to_ollama(monkeypatch):
    import eai.llm.providers.ollama as ollama_provider_module

    client = MagicMock()
    client.chat.return_value = {"message": {"content": "an answer"}}
    monkeypatch.setattr(ollama_provider_module.ollama, "Client", MagicMock(return_value=client))
    config = AppConfig.model_validate({"llm": {"provider": "ollama", "max_tokens": 64}})

    get_llm_provider_from_config(config).generate("p")

    assert client.chat.call_args.kwargs["options"] == {"temperature": 0.0}


def test_ollama_provider_has_the_default_timeout(monkeypatch):
    import eai.llm.providers.ollama as ollama_provider_module

    client_class = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(ollama_provider_module.ollama, "Client", client_class)

    get_llm_provider("ollama", model="llama3.2")

    assert client_class.call_args.kwargs["timeout"] == 120
