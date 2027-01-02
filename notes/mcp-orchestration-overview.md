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

## Lab results (3.3.2)

Run locally on 2027-01-02 with `labs/agents/mcp_search_prototype.py` against the project's server,
the 9 golden set questions, one run.

- The framework client connected (0.81 s and 0.65 s) and listed only `search`. The framework MCP
  tool is confirmed as the client.
- The real `search` result was read the same way as the stand-in's.
- `k` and `doc_type` from the config reach the server: `search` returned the same 5 passages in the
  same order as direct vector search without reranking, on 9 of 9 questions.
- Against the configured direct retrieval (with reranking), the shared passages of 5 were
  4, 4, 2, 4, 4, 2, 1, 1 and 2, in the order of the golden set. The order differed on all 9.
- The expected source was found on 8 of 9 by all three. `python-version-local-dev` missed in all.
- MCP search: 1.11 s for the first call, then 0.03 to 0.06 s.
- Configured direct retrieval: 12.66 s for the first call (it loads the reranker), then 1.49 to
  2.55 s.
- Peak memory of the client process: 92 MiB calling only MCP; 856 MiB in compare mode, which also
  loads the models for the direct searches. The server's memory was not measured.

The design stands. Without reranking the passages differ; the effect on the answers is not measured
yet (3.3.5).

## Leads

- Some of the added ask commands and scripts print extra lines besides the answer, which is not
  consistent with `rag_query`. Find which ones and what they print, then make them consistent.

## Failures and the VM (3.3.4)

- A server that cannot be reached, refuses the connection or times out at connect, and a search
  result of an unexpected shape, raise `AgentError`. A failed or timed-out search already did.
- `multi_agent_ask --retrieval mcp` chooses the path per run; `config.yml` stays `direct`.
- VM: the `mcp-client` service shares the network of the `mcp` container. The server's Host check
  is unchanged, and the client does not use the server's 700 MB limit. On the VM (2027-01-02) one question was answered this way; the mcp container peaked at 505 MiB with no OOM events.

## Test and debug (3.3.5, 2027-01-02)

### Golden set

Graph pipeline, llama3.2 local, k=5, 9 cases, 3 runs each. Errored attempts were all
`The model request failed (RemoteProtocolError): Server disconnected without sending a response.`,
on both paths; the cause is unknown.

| Run | pass/fail/xfail/xpass | Errored attempts | kp | hit | recall | MRR |
|---|---|---|---|---|---|---|
| direct, rerank | 6/1/1/1 | 0 | 0.86 | 1.00 | 1.00 | 0.81 |
| direct, no rerank | 5/2/1/1 | 4 | 0.71 | 0.88 | 0.88 | 0.75 |
| MCP, no rerank | 5/2/1/1 | 3 | 0.68 | 0.84 | 0.84 | 0.72 |
| MCP, rerank | 6/1/1/1 | 0 | 0.86 | 1.00 | 1.00 | 0.81 |

- Without reranking, both paths gave the same verdict on all 9 cases. The small gap in the metrics is
  unexplained: errored attempts are left out of the means, and the planner's queries can differ.
- `oci-compute-shape` passed with reranking and failed without it, on both paths. The MCP `search`
  tool therefore reranks now, following `reranker.enabled` (PR #273).
- With reranking, MCP matched direct on every verdict and metric above.

### Reranking the joined passages, and one query (experiment, not kept)

The passages of all queries were reranked against the question before the executor. On
`why-rag-exists` (3 runs each): today's order 0 passes (7 to 9 passages), all reranked 0 passes
(7 passages), reranked top 5 3 passes.

Full golden set, direct, 3 runs each:

| Run | pass/fail/xfail/xpass | Failed or expected to fail |
|---|---|---|
| today (`max_queries: 3`) | 6/1/1/1 | `why-rag-exists`, `python-version-local-dev` |
| reranked top 5 | 6/1/2/0 | `self-attention`, `extra-hosts-host-gateway`, `python-version-local-dev` |
| `max_queries: 1` | 7/0/2/0 | `extra-hosts-host-gateway`, `python-version-local-dev` |

An `xpass` is a correct answer on a case marked as expected to fail, so today and one query both
answer 7 of 9, on different cases. The combined rerank is not kept. `max_queries` stays 3 until the
golden set has questions that need more than one search (3.3.6).

### Connection broken

- Server stopped before a run: `Error: The MCP server at http://127.0.0.1:3001/mcp could not be used:
  ConnectError: All connection attempts failed`.
- Server stopped during a run: `Error: A search failed: MCPError: Connection closed`.

### VM

Redeployed from `main` after PR #273. One question through `mcp-client`, limit 240 s:

| Ask | Time | `mcp-client` peak |
|---|---|---|
| after `restart mcp` | 186 s | 171.5 MiB |
| warm | 118 s | 183.5 MiB |

The `mcp` container peaked at 510 MiB of 700 MB, with no OOM events or restarts. `dmesg` holds one
OOM kill, dated 2026-10-30, in a container that no longer exists.
