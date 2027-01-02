# MCP orchestration overview

Story 3.3: the multi-agent graph gets its passages through the project's MCP server.

3.3.1 (study): reading notes and a first design.

## Sources

- https://learn.microsoft.com/agent-framework/agents/tools/local-mcp-tools
- https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/executors
- The installed `agent_framework/_mcp.py` (1.29.0) and `src/eai/mcp/server/`.

## Starting point

- The graph's retriever calls `retrieve_chunks` directly and synchronously, with `retrieval.mode`,
  `retrieval.top_k`, `retrieval.doc_type` and the reranker from `config.yml`.
- The MCP server has `search(query, k, doc_type)` (vector search only, no reranking) and `ask` (the
  whole RAG pipeline).
- `agent-framework-core` 1.29.0 and `mcp` 2.3.0 are pinned.

## Reading notes

- Client classes: `MCPStdioTool` (starts a local process) and `MCPStreamableHTTPTool` (connects to a
  URL). The framework creates and closes the `mcp` client itself, or takes one as `mcp_client=`.
- Calling a tool from code, without the model: `await tool.call_tool("search", query=..., k=...,
  doc_type=...)`. An executor handler is async, so the retriever can await it.
- Arguments the tool does not declare are dropped without an error (`top_k` instead of `k` is lost).
- Limiting the exposed tools: `allowed_tools=["search"]`.
- Timeouts: `request_timeout` defaults to 30 s and applies to each request, not to the whole run.
- Result: `call_tool` returns a list of `Content`, not a `CallToolResult`. For `search` it was one
  text item holding JSON, `{"result": [hit, ...]}`.
- A hit has `id`, `source`, `chunk_index`, `doc_type`, `text` and `distance`.
- Errors: a failed tool call, or a call while not connected, raises `ToolExecutionException`. A lost
  connection is retried once.

The result and error points were tried with a small stand-in server that has the same `search`
signature, not with the project's server.

## Options

| Question | Options | Choice | Reason |
|---|---|---|---|
| Who calls the tool | Retriever code, or an agent | Retriever code | Fixed step; no extra model calls and no rewriting of the queries |
| Tool | `search`, or `ask` | `search` | The graph generates the answer itself; `ask` would run the whole pipeline inside it |
| Transport | stdio, or streamable HTTP | Streamable HTTP | Uses the running server; stdio would start a second server process |
| Client | Framework MCP tool, or the project's MCP client | Framework MCP tool, to be confirmed in the lab | Handles the connection, timeouts and the allowed tools |
| Direct path | Keep behind a setting, or remove | Keep, and keep it the default | Needed for comparison and for tests without a server |

## Design

- Settings (names to be confirmed): `agent.retrieval` (`direct` or `mcp`, default `direct`) and
  `agent.mcp_url`.
- `Retrieve` becomes async, so the direct and MCP retrievals have the same shape.
- The MCP retrieval passes `k` and `doc_type` from the config. Without `doc_type`, `search` reads the
  whole corpus, while the direct path reads `primary`.
- The hits are turned back into `Chunk` objects, so the executor does not change.
- One connection per run, shared by the queries of that run, with `allowed_tools=["search"]`.
- `request_timeout`: 120 s to start with, as the model clients have; adjust after measuring.
- A failed search stays an `AgentError` on one line.

## Open questions for the lab

- Does the framework client connect to the project's server and list its tools?
- Is the real `search` result the same shape as with the stand-in server?
- How much do the answers change without reranking, and without `retrieval.mode`?
- What does the connection cost in time and memory?
- The VM: the server accepts only loopback `Host` names, so another container calling
  `http://mcp:3001` gets 421 (tried on the stand-in server with the same check). Either run the
  command inside the `mcp` container (700 MB limit) or allow the service name.
- The server runs one `search` at a time, and its first call waits for the set-up. Is 120 s enough
  on the VM?

## Leads

- Some of the added ask commands and scripts print extra lines besides the answer, which is not
  consistent with `rag_query`. Find which ones and what they print, then make them consistent.