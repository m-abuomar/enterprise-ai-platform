"""Hello MCP client (Story 2.1.4): calls the hello server over stdio or a URL.

Run from the repo root: python -m labs.mcp.hello.mcp_hello_client [--mode stdio|url]
"""

import argparse
import asyncio
import sys

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

DEFAULT_URL = "http://127.0.0.1:3001/mcp"


def make_client(mode: str, url: str) -> Client:
    if mode == "url":
        return Client(url)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "labs.mcp.hello.mcp_hello_server"],
    )
    return Client(stdio_client(params))


async def run(mode: str, url: str) -> None:
    async with make_client(mode, url) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])

        result = await client.call_tool("add", {"a": 1, "b": 2})
        print("add(1, 2):", result.structured_content, "is_error =", result.is_error)

        result = await client.call_tool("fail", {})
        print("fail():", result.content[0].text, "is_error =", result.is_error)

        resource = await client.read_resource("greeting://world")
        print("greeting://world:", resource.contents[0].text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Hello MCP client")
    parser.add_argument("--mode", choices=["stdio", "url"], default="stdio")
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    asyncio.run(run(args.mode, args.url))


if __name__ == "__main__":
    main()
