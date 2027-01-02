"""The answer paths `rag_eval` can measure: the plain query, the agent and the multi-agent graph.

Each builder takes a connected adapter and the run's config and returns a function from a question
to {"answer", "sources", "contexts"}, the shape eai.evaluation.runner scores. For the agents the
passages are those their searches returned, in call order and without duplicates.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from eai.agents.common import Retrieve
    from eai.chunking.chunk import Chunk
    from eai.settings import AppConfig
    from eai.vector_db.base import VectorDBAdapter

AnswerFn = Callable[[str], dict[str, Any]]


def _recording(retrieve: Retrieve) -> tuple[Retrieve, dict[tuple[str, str], Chunk]]:
    """retrieve, and the passages it returns as they arrive, keyed to drop repeats."""
    found: dict[tuple[str, str], Chunk] = {}

    async def record(query: str) -> list[Chunk]:
        chunks = await retrieve(query)
        for chunk in chunks:
            found.setdefault((chunk.source_id, chunk.text), chunk)
        return chunks

    return record, found


def _result(answer: str, found: dict[tuple[str, str], Chunk]) -> dict[str, Any]:
    return {
        "answer": answer,
        "sources": [chunk.source_id for chunk in found.values()],
        "contexts": [chunk.text for chunk in found.values()],
    }


def _plain(adapter: VectorDBAdapter, config: AppConfig) -> Callable[[AppConfig], AnswerFn]:
    from eai.llm.base import get_llm_provider_from_config
    from eai.rag.query import answer_question

    llm_provider = get_llm_provider_from_config(config)

    def answer_for(run_config: AppConfig) -> AnswerFn:
        return lambda question: answer_question(adapter, llm_provider, question, config=run_config)

    return answer_for


def _agent(adapter: VectorDBAdapter, config: AppConfig) -> Callable[[AppConfig], AnswerFn]:
    from eai.agents.common import build_client, build_retrieve, output_limit
    from eai.agents.search_agent import ask_agent, build_search

    build_client(config)  # fail at set-up, not once per case

    def answer_for(run_config: AppConfig) -> AnswerFn:
        def answer(question: str) -> dict[str, Any]:
            retrieve, found = _recording(build_retrieve(adapter, run_config))
            text = asyncio.run(
                ask_agent(
                    question,
                    build_client(run_config),  # its async client belongs to one event loop
                    build_search(adapter, run_config, retrieve),
                    run_config.llm.temperature,
                    max_tool_rounds=run_config.agent.max_tool_rounds,
                    max_tokens=output_limit(run_config),
                )
            )
            return _result(text, found)

        return answer

    return answer_for


def _graph(adapter: VectorDBAdapter, config: AppConfig) -> Callable[[AppConfig], AnswerFn]:
    from eai.agents.common import build_client, output_limit
    from eai.agents.multi_agent import ask_multi_agent
    from eai.agents.retrieval import open_retrieve

    build_client(config)  # fail at set-up, not once per case

    def answer_for(run_config: AppConfig) -> AnswerFn:
        async def run(question: str) -> dict[str, Any]:
            async with open_retrieve(run_config, adapter) as retrieve:
                record, found = _recording(retrieve)
                text = await ask_multi_agent(
                    question,
                    build_client(run_config),  # its async client belongs to one event loop
                    record,
                    run_config.llm.prompt,
                    run_config.llm.temperature,
                    max_queries=run_config.agent.max_queries,
                    max_tokens=output_limit(run_config),
                )
            return _result(text, found)

        def answer(question: str) -> dict[str, Any]:
            return asyncio.run(run(question))

        return answer

    return answer_for


PIPELINES = {"plain": _plain, "agent": _agent, "graph": _graph}
