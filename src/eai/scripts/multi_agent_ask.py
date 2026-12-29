"""Ask the planner, retriever and executor (usage: make multi-agent-ask QUESTION="...")."""

import argparse
import asyncio
import sys

from eai.agents.multi_agent import ask_multi_agent
from eai.agents.search_agent import AgentError, build_client, build_retrieve, output_limit
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.text import one_line
from eai.vector_db.base import get_adapter


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the multi-agent graph a question.")
    parser.add_argument("--question", required=True)
    args = parser.parse_args(argv)

    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    try:
        adapter.connect()
    except Exception as error:
        # Each backend raises its own type (Chroma raises ValueError), some over several lines.
        detail = one_line(error)
        sys.exit(
            f"Error: could not connect to the {config.vector_db} vector database "
            f"({type(error).__name__}: {detail})"
        )
    try:
        answer = asyncio.run(
            ask_multi_agent(
                args.question,
                build_client(config),
                build_retrieve(adapter, config),
                config.llm.prompt,
                config.llm.temperature,
                max_queries=config.agent.max_queries,
                max_tokens=output_limit(config),
            )
        )
    except AgentError as error:
        sys.exit(f"Error: {error}")
    print(answer)


if __name__ == "__main__":
    main()
