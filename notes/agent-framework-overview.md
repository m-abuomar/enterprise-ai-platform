# Agent framework overview

Story 3.1: choose the agent framework for Story 3.2 (planner, retriever, executor).

## What the project needs

- Planner, retriever and executor roles (designed in Story 3.2).
- Reuse of the existing RAG search, directly or through the MCP server (`search`, `ask`).
- Models: Ollama (llama3.2) locally, Cloudflare Workers AI (Granite micro) on the VM.
- The current `LLMProvider` only has `generate(prompt) -> str`: no chat messages or tool calls.
- Python 3.12, with no conflicts with the current pins.
- Memory: the VM has little to spare; the `mcp` service limit is 700 MiB.

## Selection criteria

| ID | Area | Criterion | Level |
|---|---|---|---|
| D1 | Design | Supports planner, retriever and executor | must |
| D2 | Design | State, step limits and error handling | must |
| I1 | Integration | Works with Ollama | must |
| I2 | Integration | Works with Cloudflare Workers AI | must |
| I3 | Integration | Uses MCP tools | nice |
| E1 | Engineering | Testable with a fake model | must |
| E2 | Engineering | Tracing of each step | nice |
| C1 | Cost to run | No conflicts with current pins | must |
| C2 | Cost to run | Dependency size and memory fit the VM | must |
| H1 | Project health | Licence allows use in a public repo | must |
| H2 | Project health | Latest release and rate of breaking changes | nice |
| H3 | Project health | Telemetry is off or can be turned off | must |

## LangGraph

Checked 2026-12-26: langgraph 1.3.6, langgraph-prebuilt 1.2.0, langchain-core 1.9.6, MIT.
Versions, licence and requirements are from PyPI; the rest is from reading, not tested.

| ID | Finding |
|---|---|
| D1 | Graph nodes and conditional edges; prebuilt agent patterns |
| D2 | Typed state, checkpointers, `recursion_limit`, node `RetryPolicy` |
| I1 | `langchain-ollama` 1.2.0 (`ChatOllama`); needs `ollama>=0.6.3`, pinned 0.6.2 |
| I2 | `langchain-cloudflare` 0.4.5 (`ChatCloudflareWorkersAI`); also pulls in SQLAlchemy |
| I3 | `langchain-mcp-adapters` 0.3.2 needs `mcp<2.0.0`; pinned 2.3.0, so it conflicts |
| E1 | Fake chat models in `langchain-core`; tool calls to test in 3.1.2 |
| E2 | LangSmith (hosted service) or callback handlers |
| C1 | Needs `langchain-core>=1.4.7`, pinned 1.5.3 is enough; full resolve to test in 3.1.2 |
| C2 | To test in 3.1.2 |
| H1 | MIT |
| H2 | Frequent releases (latest 2026-12-22); breaking-change rate not confirmed |
| H3 | Tracing is off unless enabled; other telemetry to test in 3.1.2 |
