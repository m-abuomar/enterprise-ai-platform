"""Skip a real-model test when the model cannot be used."""

import ollama
import pytest

from eai.settings import AppConfig


def require_ollama_model():
    """Skip unless Ollama is reachable and has the configured model.

    Asks Ollama for its model list, which loads no model. Only a refused connection or a
    missing model skips; any other failure is left to fail the test.
    """
    llm = AppConfig.load().llm
    if llm.provider != "ollama":
        pytest.skip(f"the configured LLM provider is {llm.provider!r}, not Ollama")
    try:
        listed = ollama.Client().list()
    except ConnectionError:
        pytest.skip("Ollama not reachable: skipping the real-model test")
    model = llm.model_name
    names = [item.model for item in listed.models]
    if not any(name == model or name.startswith(model + ":") for name in names):
        pytest.skip(f"Ollama has no model {model!r} pulled")
