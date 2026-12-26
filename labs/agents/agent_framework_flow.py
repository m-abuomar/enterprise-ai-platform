"""Microsoft Agent Framework prototype: one agent with one tool.

Run from the repository root with the Agent Framework virtual environment:
  PYTHONPATH=src:. ~/venvs/eai-agent-framework/bin/python -m labs.agents.agent_framework_flow
"""

import asyncio

from agent_framework import Agent, tool

from labs.agents.shared import INSTRUCTIONS, QUESTION, TOOL_DESCRIPTION, Search, build_search


async def run(question: str, search: Search, client):
    """Returns the agent response; .messages holds the steps and .text the answer."""

    @tool(description=TOOL_DESCRIPTION, approval_mode="never_require")
    def search_docs(query: str) -> str:
        return search(query)

    agent = Agent(
        client,
        INSTRUCTIONS,
        tools=[search_docs],
        default_options={"temperature": 0.0},
    )
    return await agent.run(question)


def main() -> None:
    from agent_framework.ollama import OllamaChatClient

    from eai.settings import AppConfig, DeploymentSettings

    client = OllamaChatClient(
        model=AppConfig.load().llm.model_name,
        host=DeploymentSettings().ollama_host,
    )
    response = asyncio.run(run(QUESTION, build_search(), client))
    contents = [c for m in response.messages for c in m.contents]
    calls = [c for c in contents if c.type == "function_call"]
    for call in calls:
        print(f"TOOL CALL: {call.name} {call.arguments}")
    for c in contents:
        if c.type == "function_result":
            result = str(c.result)
            print(f"TOOL RESULT ({len(result)} characters): {result[:200]!r}")
    print(f"TOOL CALLS: {len(calls)}")
    print(f"ANSWER: {response.text}")


if __name__ == "__main__":
    main()
