# tests/test_llm.py
from unittest.mock import MagicMock

import pytest

from eai.llm.base import LLMProvider, get_llm_provider, get_llm_provider_from_config
from eai.settings import AppConfig, LLMConfig


def test_get_llm_provider_unknown_raises():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm_provider("nonexistent")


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


class CapturingLLM(LLMProvider):
    """Fake provider that records the prompt it is given."""

    def __init__(self):
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return "an answer"


def captured_prompt(question, documents, metadatas):
    """The prompt that answer_from_context sends to the provider."""
    llm = CapturingLLM()
    llm.answer_from_context(question, documents, metadatas)
    return llm.prompts[0]


def test_answer_from_context_returns_the_providers_answer():
    llm = CapturingLLM()
    answer = llm.answer_from_context("q?", ["text"], [{"source": "f.md"}])
    assert answer == "an answer"
    assert len(llm.prompts) == 1


# --- Characterization (1.9.7): pins today's exact prompt text, whitespace included. ---
# The prompt is part of what the golden-set evaluation measures, so any change to it must be
# deliberate. These tests must keep passing, unchanged, through the refactor and the config move.

EXPECTED_TWO_CHUNKS = (
    "You are answering questions using only the provided context.\n"
    "Cite the source filename for any claim you make. If the context doesn't\n"
    "contain the answer, say so — do not guess.\n"
    "\n"
    "Context:\n"
    "[Source: a.md]\nalpha text\n"
    "\n"
    "[Source: b.md]\nbeta text\n"
    "\n"
    "Question: What is alpha?\n"
    "Answer:"
)

EXPECTED_NO_CHUNKS = (
    "You are answering questions using only the provided context.\n"
    "Cite the source filename for any claim you make. If the context doesn't\n"
    "contain the answer, say so — do not guess.\n"
    "\n"
    "Context:\n"
    "\n"
    "\n"
    "Question: q?\n"
    "Answer:"
)


def test_prompt_text_is_pinned_exactly():
    metadatas = [{"source": "a.md", "chunk_index": 0}, {"source": "b.md", "chunk_index": 1}]
    prompt = captured_prompt("What is alpha?", ["alpha text", "beta text"], metadatas)
    assert prompt == EXPECTED_TWO_CHUNKS


def test_prompt_text_with_no_chunks_is_pinned_exactly():
    assert captured_prompt("q?", [], []) == EXPECTED_NO_CHUNKS
