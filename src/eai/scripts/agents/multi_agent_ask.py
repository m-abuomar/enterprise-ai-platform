"""Ask the planner, retriever and executor (usage: make multi-agent-ask QUESTION="...")."""

import argparse
import asyncio
import logging
import sys

from eai.agents.common import AgentError, build_client, output_limit
from eai.agents.multi_agent import ask_multi_agent
from eai.agents.retrieval import open_retrieve
from eai.scripts.setup_errors import SetupError, setup_step
from eai.settings import AppConfig
from eai.vector_db.base import VectorDBAdapter
from eai.vector_db.connect import VectorDBConnectionError, connect_from_config


async def _ask(question: str, config: AppConfig, adapter: VectorDBAdapter | None) -> str:
    async with open_retrieve(config, adapter) as retrieve:
        return await ask_multi_agent(
            question,
            build_client(config),
            retrieve,
            config.llm.prompt,
            config.llm.temperature,
            max_queries=config.agent.max_queries,
            max_tokens=output_limit(config),
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the multi-agent graph a question.")
    parser.add_argument("--question", required=True)
    parser.add_argument(
        "--retrieval",
        choices=["direct", "mcp"],
        help="Where the passages come from. Defaults to agent.retrieval in config.yml.",
    )
    args = parser.parse_args(argv)
    # After a lost connection the framework also warns that it could not close it; the error
    # line below is the report.
    logging.getLogger("agent_framework").setLevel(logging.ERROR)

    try:
        with setup_step("load the configuration"):
            config = AppConfig.load()
        if args.retrieval:
            config.agent.retrieval = args.retrieval
        adapter = None
        # Through MCP the server searches, so no database or model is loaded here.
        if config.agent.retrieval == "direct":
            with setup_step("set up the search"):
                adapter = connect_from_config(config)
    except (SetupError, VectorDBConnectionError) as error:
        sys.exit(f"Error: {error}")
    try:
        answer = asyncio.run(_ask(args.question, config, adapter))
    except AgentError as error:
        sys.exit(f"Error: {error}")
    print(answer)


if __name__ == "__main__":
    main()
