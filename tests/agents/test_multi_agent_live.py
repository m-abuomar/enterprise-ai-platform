"""Planner, retriever and executor with the configured Ollama model and a fake search.

Skipped where Ollama or its model is missing.
"""

import asyncio

import pytest

from eai.agents.common import build_client
from eai.agents.multi_agent import ask_multi_agent
from eai.chunking.chunk import Chunk
from eai.settings import AppConfig
from tests.support.ollama_model import require_ollama_model

pytestmark = pytest.mark.live

QUESTION = "What is the release code of the Zephyr project?"
PASSAGE = Chunk(
    id="zephyr.md:0",
    text="The release code of the Zephyr project is 7421.",
    source_id="zephyr.md",
    chunk_index=0,
)


def test_real_model_plans_searches_and_answers_from_the_passages():
    require_ollama_model()
    config = AppConfig.load()
    # agent.model_name would win over the model that require_ollama_model() checked.
    config.agent.model_name = None
    queries = []

    async def retrieve(query):
        queries.append(query)
        return [PASSAGE]

    answer = asyncio.run(
        ask_multi_agent(
            QUESTION,
            build_client(config),
            retrieve,
            config.llm.prompt,
            config.llm.temperature,
            max_queries=config.agent.max_queries,
        )
    )

    # The question itself, then at least one query the planner added.
    assert queries[0] == QUESTION
    assert len(queries) > 1
    assert "7421" in answer
