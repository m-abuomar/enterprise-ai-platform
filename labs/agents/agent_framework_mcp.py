"""Agent Framework: the flow with the MCP server's search tool, over stdio (X8).

Uses the framework's own MCPStdioTool. Needs Ollama and Chroma.

PYTHONPATH=src:. ~/venvs/eai-agent-framework/bin/python -m labs.agents.agent_framework_mcp
"""

import asyncio
import os
import sys

from agent_framework import Agent, MCPStdioTool

from labs.agents.agent_framework_flow import build_client
from labs.agents.shared import INSTRUCTIONS, QUESTION, parse_provider


async def ask(question: str, client):
    """Starts the server, runs the agent with its search tool and returns the response."""
    server = MCPStdioTool(
        name="project",
        command=sys.executable,
        args=["-m", "eai.mcp.server"],
        env=dict(os.environ),
        allowed_tools=["search"],
        load_prompts=False,
        approval_mode="never_require",
        request_timeout=600,  # the first call waits for the server's set-up
    )
    async with server:
        agent = Agent(
            client,
            INSTRUCTIONS.replace("search_docs", "search"),
            tools=server,
            default_options={"temperature": 0.0},
        )
        return await agent.run(question)


def main() -> None:
    response = asyncio.run(ask(QUESTION, build_client(parse_provider())))
    for content in (c for m in response.messages for c in m.contents):
        if content.type == "function_call":
            print(f"TOOL CALL: {content.name} {content.arguments}")
        elif content.type == "function_result":
            result = str(content.result)
            print(f"TOOL RESULT ({len(result)} characters): {result[:200]!r}")
    print(f"ANSWER: {response.text}")


if __name__ == "__main__":
    main()
