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
