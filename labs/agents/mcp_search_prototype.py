"""The MCP `search` tool called from code with Agent Framework (3.3.2).

Needs `make up` and, in a second terminal, `make mcp-server MCP_TRANSPORT=streamable-http`.
Piped into the running app container, so the server is on 127.0.0.1:
    docker compose exec -T app python - mcp     < labs/agents/mcp_search_prototype.py
    docker compose exec -T app python - compare < labs/agents/mcp_search_prototype.py
mcp only calls the server, so its peak memory is the client's own. compare also searches
directly, with the config's settings and again as plain vector search without reranking.
"""

import asyncio
import json
import resource
import sys
import time

from agent_framework import MCPStreamableHTTPTool

from eai.agents.common import build_retrieve
from eai.chunking.chunk import Chunk
from eai.evaluation.golden_set import load_golden_set
from eai.settings import AppConfig
from eai.settings.overrides import apply_config_overrides
from eai.vector_db.connect import connect_from_config

URL = "http://127.0.0.1:3001/mcp"


async def mcp_search(tool: MCPStreamableHTTPTool, query: str, config: AppConfig) -> list[Chunk]:
    content = await tool.call_tool(
        "search", query=query, k=config.retrieval.top_k, doc_type=config.retrieval.doc_type or ""
    )
    hits = json.loads(content[0].text)["result"]
    return [
        Chunk.from_stored(
            hit["id"],
            hit["text"],
            {key: hit[key] for key in ("source", "chunk_index", "doc_type")},
        )
        for hit in hits
    ]


async def timed(call):
    start = time.perf_counter()
    return await call, time.perf_counter() - start


async def main(mode: str) -> None:
    config = AppConfig.load()
    cases = load_golden_set()
    if mode == "compare":
        adapter = connect_from_config(config)
        configured = build_retrieve(adapter, config)
        plain = build_retrieve(
            adapter, apply_config_overrides(config, mode="vector", reranker=False)
        )
    start = time.perf_counter()
    async with MCPStreamableHTTPTool(
        name="eai",
        url=URL,
        allowed_tools=["search"],
        load_prompts=False,
        request_timeout=120,
    ) as tool:
        print(f"connected in {time.perf_counter() - start:.2f} s")
        print("tools:", [function.name for function in tool.functions])
        for case in cases:
            start = time.perf_counter()
            chunks = await mcp_search(tool, case.question, config)
            seconds = time.perf_counter() - start
            found = any(case.expected_source in chunk.source_id for chunk in chunks)
            print(f"\n{case.id}\n  mcp:        {len(chunks)} passages, {seconds:.2f} s, ", end="")
            print(f"expected source {'found' if found else 'missing'}")
            if mode != "compare":
                continue
            ids = [chunk.id for chunk in chunks]
            for label, retrieve in (("configured", configured), ("plain", plain)):
                direct, seconds = await timed(retrieve(case.question))
                direct_ids = [chunk.id for chunk in direct]
                found = any(case.expected_source in chunk.source_id for chunk in direct)
                print(f"  {label + ':':<11} {len(direct)} passages, {seconds:.2f} s, ", end="")
                print(f"expected source {'found' if found else 'missing'}, ", end="")
                print(f"{len(set(ids) & set(direct_ids))} shared with mcp, ", end="")
                print(f"same order: {ids == direct_ids}")
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(f"\npeak memory of this process: {peak} MiB")


if __name__ == "__main__":
    selected = sys.argv[1] if len(sys.argv) > 1 else ""
    if selected not in ("mcp", "compare"):
        sys.exit("Usage: python - mcp|compare < labs/agents/mcp_search_prototype.py")
    asyncio.run(main(selected))
