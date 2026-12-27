"""Ask the agent a question (usage: make agent-ask QUESTION="...")."""

import argparse
import asyncio
import sys

from eai.agents.search_agent import AgentError, ask_agent, build_client, build_search
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.vector_db.base import get_adapter


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the agent a question.")
    parser.add_argument("--question", required=True)
    args = parser.parse_args(argv)

    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    adapter.connect()
    try:
        answer = asyncio.run(
            ask_agent(
                args.question,
                build_client(config),
                build_search(adapter, config),
                config.llm.temperature,
                max_tool_rounds=config.agent.max_tool_rounds,
            )
        )
    except AgentError as error:
        sys.exit(f"Error: {error}")
    print(answer)


if __name__ == "__main__":
    main()
