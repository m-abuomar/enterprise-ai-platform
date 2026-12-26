"""LangGraph: the flow with the MCP server's search tool, over stdio (X8).

langchain-mcp-adapters needs mcp<2 (the project pins 2.3.0), so the tool is wrapped by hand
with the MCP SDK's client. Needs Ollama and Chroma.

PYTHONPATH=src:. ~/venvs/eai-langgraph/bin/python -m labs.agents.langgraph_mcp
"""

import os
import sys

from anyio.from_thread import start_blocking_portal
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from labs.agents.langgraph_flow import build_model, run
from labs.agents.shared import QUESTION, parse_provider


def ask(question: str, model) -> list:
    """Starts the server, runs the flow with its search tool and returns the messages."""
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "eai.mcp.server"], env=dict(os.environ)
    )
    # The flow is synchronous and the MCP client is not: the portal runs the client.
    with start_blocking_portal() as portal:
        with portal.wrap_async_context_manager(Client(stdio_client(params))) as client:

            def search(query: str) -> str:
                result = portal.call(client.call_tool, "search", {"query": query})
                return "\n\n".join(c.text for c in result.content if c.type == "text")

            return run(question, search, model)


def main() -> None:
    messages = ask(QUESTION, build_model(parse_provider()))
    for message in messages:
        for call in getattr(message, "tool_calls", []):
            print(f"TOOL CALL: {call['name']} {call['args']}")
        if message.type == "tool":
            print(f"TOOL RESULT ({len(message.content)} characters): {message.content[:200]!r}")
    print(f"ANSWER: {messages[-1].content}")


if __name__ == "__main__":
    main()
