"""The agent with the configured Ollama model and a fake search (no vector database).

Skipped where Ollama or its model is missing.
"""

import asyncio

import pytest

from eai.agents.common import build_client
from eai.agents.search_agent import ask_agent
from eai.settings import AppConfig
from tests.support.ollama_model import require_ollama_model

pytestmark = pytest.mark.live

PASSAGE = "Source: zephyr.md\nThe release code of the Zephyr project is 7421."


def test_real_model_searches_and_answers_from_the_result():
    require_ollama_model()
    config = AppConfig.load()
    # agent.model_name would win over the model that require_ollama_model() checked.
    config.agent.model_name = None
    queries = []

    async def search(query):
        queries.append(query)
        return PASSAGE

    answer = asyncio.run(
        ask_agent(
            "What is the release code of the Zephyr project?",
            build_client(config),
            search,
            config.llm.temperature,
            max_tool_rounds=config.agent.max_tool_rounds,
        )
    )

    assert queries
    assert "7421" in answer
