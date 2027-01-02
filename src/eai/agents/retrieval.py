"""The multi-agent graph's retrieval: direct, or through the MCP server's `search` tool.

`agent.retrieval` chooses. `search` is vector search, so retrieval.mode does not apply to it;
retrieval.top_k, retrieval.doc_type and reranker.enabled do. The server reranks with its own
reranker.model_name and hybrid_search.candidate_depth.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agent_framework import MCPStreamableHTTPTool
from agent_framework.exceptions import ToolException

from eai.agents import common
from eai.chunking.chunk import Chunk
from eai.mcp.client.consumer import exception_leaves
from eai.settings import AppConfig
from eai.text import one_line
from eai.vector_db.base import VectorDBAdapter


def _mcp_retrieve(tool: MCPStreamableHTTPTool, config: AppConfig) -> common.Retrieve:
    async def retrieve(query: str) -> list[Chunk]:
        try:
            content = await tool.call_tool(
                "search",
                query=query,
                k=config.retrieval.top_k,
                # "" is the server's "whole corpus"; leaving doc_type out means the same.
                doc_type=config.retrieval.doc_type or "",
                rerank=config.reranker.enabled,
            )
        except ToolException as error:
            # The framework's message for a timeout is a tuple of the error and its repr.
            raise common.AgentError(_cause_of(error)) from error
        try:
            return [
                Chunk.from_stored(
                    hit["id"],
                    hit["text"],
                    {key: hit[key] for key in ("source", "chunk_index", "doc_type")},
                )
                for hit in json.loads(content[0].text)["result"]
            ]
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            raise common.AgentError(
                f"The MCP search returned an unexpected result ({type(error).__name__}: "
                f"{one_line(error)})"
            ) from error

    return retrieve


@asynccontextmanager
async def open_retrieve(
    config: AppConfig, adapter: VectorDBAdapter | None
) -> AsyncIterator[common.Retrieve]:
    """The retrieval of one run; in mcp mode it holds one connection and needs no adapter."""
    if config.agent.retrieval == "direct":
        yield common.build_retrieve(adapter, config)
        return
    url = config.agent.mcp_url
    try:
        async with MCPStreamableHTTPTool(
            name="eai",
            url=url,
            allowed_tools=["search"],
            load_prompts=False,
            request_timeout=config.agent.mcp_timeout,
        ) as tool:
            yield _mcp_retrieve(tool, config)
    except ToolException as error:
        raise common.AgentError(
            f"The MCP server at {url} could not be used: {_cause_of(error)}"
        ) from error


def _cause_of(error: ToolException) -> str:
    """The exceptions at the bottom of the error; the framework's own message can hide them."""
    leaves = exception_leaves(error.__cause__ or error)
    return "; ".join(f"{type(leaf).__name__}: {one_line(leaf)}" for leaf in leaves)
