# tests/test_llm_providers.py
from unittest.mock import MagicMock

import pytest

from eai.llm_providers import get_llm_provider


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
