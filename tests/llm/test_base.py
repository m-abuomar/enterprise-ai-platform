"""Tests for src/eai/llm/base.py: the registry, the provider contract and the LLM settings."""

import pytest
from pydantic import ValidationError

from eai.llm.base import LLMProvider, get_llm_provider
from eai.settings import AppConfig, LLMConfig, PromptConfig


def test_get_llm_provider_unknown_raises():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm_provider("nonexistent")


class CapturingLLM(LLMProvider):
    """Fake provider that records the prompt it is given."""

    def __init__(self):
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return "an answer"


def captured_prompt(question, documents, metadatas, prompt=None):
    """The prompt that answer_from_context sends to the provider."""
    llm = CapturingLLM()
    llm.answer_from_context(question, documents, metadatas, prompt)
    return llm.prompts[0]


def test_answer_from_context_returns_the_providers_answer():
    llm = CapturingLLM()
    answer = llm.answer_from_context("q?", ["text"], [{"source": "f.md"}])
    assert answer == "an answer"
    assert len(llm.prompts) == 1


def test_answer_from_context_sends_the_grounded_prompt():
    prompt = PromptConfig(template="{context}|{question}")

    sent = captured_prompt("q?", ["text"], [{"source": "a.md"}], prompt)

    assert sent == "[Source: a.md]\ntext|q?"


def test_llm_config_timeout_defaults_to_120_seconds():
    assert LLMConfig().timeout == 120


def test_llm_config_timeout_must_be_positive():
    with pytest.raises(ValidationError):
        LLMConfig(timeout=0)


def test_from_config_passes_the_llm_settings_to_the_constructor():
    class RecordingLLM(CapturingLLM):
        def __init__(self, **kwargs):
            super().__init__()
            self.kwargs = kwargs

    config = AppConfig(
        llm=LLMConfig(model_name="m", temperature=0.5, keep_alive="1m", timeout=7, max_tokens=99)
    )

    assert RecordingLLM.from_config(config).kwargs == {
        "model": "m",
        "temperature": 0.5,
        "keep_alive": "1m",
        "timeout": 7,
        "max_tokens": 99,
    }
