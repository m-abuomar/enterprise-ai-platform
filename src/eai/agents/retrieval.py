"""The multi-agent graph's retrieval: direct, or through the MCP server's `search` tool.

`agent.retrieval` chooses. `search` is plain vector search, so retrieval.mode and the reranker do
not apply to it; retrieval.top_k and retrieval.doc_type do.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agent_framework import MCPStreamableHTTPTool

from eai.agents import common
from eai.chunking.chunk import Chunk
from eai.settings import AppConfig
from eai.vector_db.base import VectorDBAdapter


def _mcp_retrieve(tool: MCPStreamableHTTPTool, config: AppConfig) -> common.Retrieve:
    async def retrieve(query: str) -> list[Chunk]:
        content = await tool.call_tool(
            "search",
            query=query,
            k=config.retrieval.top_k,
            # "" is the server's "whole corpus"; leaving doc_type out means the same.
            doc_type=config.retrieval.doc_type or "",
        )
        return [
            Chunk.from_stored(
                hit["id"],
                hit["text"],
                {key: hit[key] for key in ("source", "chunk_index", "doc_type")},
            )
            for hit in json.loads(content[0].text)["result"]
        ]

    return retrieve


@asynccontextmanager
async def open_retrieve(
    config: AppConfig, adapter: VectorDBAdapter | None
) -> AsyncIterator[common.Retrieve]:
    """The retrieval of one run; in mcp mode it holds one connection and needs no adapter."""
    if config.agent.retrieval == "direct":
        yield common.build_retrieve(adapter, config)
        return
    async with MCPStreamableHTTPTool(
        name="eai",
        url=config.agent.mcp_url,
        allowed_tools=["search"],
        load_prompts=False,
        request_timeout=config.agent.mcp_timeout,
    ) as tool:
        yield _mcp_retrieve(tool, config)
