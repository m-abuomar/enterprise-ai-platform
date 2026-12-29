"""Ask the planner, retriever and executor (usage: make multi-agent-ask QUESTION="...")."""

import argparse
import asyncio
import sys

from eai.agents.common import AgentError, build_client, build_retrieve, output_limit
from eai.agents.multi_agent import ask_multi_agent
from eai.settings import AppConfig
from eai.vector_db.connect import VectorDBConnectionError, connect_from_config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the multi-agent graph a question.")
    parser.add_argument("--question", required=True)
    args = parser.parse_args(argv)

    config = AppConfig.load()
    try:
        adapter = connect_from_config(config)
    except VectorDBConnectionError as error:
        sys.exit(f"Error: {error}")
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
