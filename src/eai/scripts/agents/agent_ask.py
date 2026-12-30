"""Ask the agent a question (usage: make agent-ask QUESTION="...")."""

import argparse
import asyncio
import sys

from eai.agents.common import AgentError, build_client, output_limit
from eai.agents.search_agent import ask_agent, build_search
from eai.scripts.setup_errors import SetupError, setup_step
from eai.settings import AppConfig
from eai.vector_db.connect import VectorDBConnectionError, connect_from_config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the agent a question.")
    parser.add_argument("--question", required=True)
    args = parser.parse_args(argv)

    try:
        with setup_step("load the configuration"):
            config = AppConfig.load()
        with setup_step("set up the search"):
            adapter = connect_from_config(config)
    except (SetupError, VectorDBConnectionError) as error:
        sys.exit(f"Error: {error}")
    try:
        answer = asyncio.run(
            ask_agent(
                args.question,
                build_client(config),
                build_search(adapter, config),
                config.llm.temperature,
                max_tool_rounds=config.agent.max_tool_rounds,
                max_tokens=output_limit(config),
            )
        )
    except AgentError as error:
        sys.exit(f"Error: {error}")
    print(answer)


if __name__ == "__main__":
    main()
