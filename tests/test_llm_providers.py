# tests/test_llm_providers.py

import pytest

from eai.llm_providers import get_llm_provider


def test_get_llm_provider_unknown_raises():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm_provider("nonexistent")


def test_ollama_provider_generate(mocker):
    mock_client = mocker.patch("eai.llm_providers.ollama.ollama.Client")
    mock_client.return_value.chat.return_value = {"message": {"content": "mocked answer"}}
    provider = get_llm_provider("ollama", model="llama3.2")
    assert provider.generate("test prompt") == "mocked answer"
