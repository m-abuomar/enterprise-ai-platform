"""Builds what the agents need from the configuration, without asking the model anything.

Used by eai.scripts.smoke_checks: it shows that the agent code and its libraries load and that the
model client can be built with the machine's settings.
"""

from eai.agents import search_agent  # noqa: F401  (the single agent has to import too)
from eai.agents.common import build_client, output_limit
from eai.agents.multi_agent import build_workflow
from eai.settings import AppConfig


def check_agents(config: AppConfig) -> str:
    """The name of the client class, or the error that stops the agents from being built."""
    client = build_client(config)
    build_workflow(
        client,
        lambda query: [],
        config.llm.prompt,
        config.llm.temperature,
        max_queries=config.agent.max_queries,
        max_tokens=output_limit(config),
    )
    return type(client).__name__
