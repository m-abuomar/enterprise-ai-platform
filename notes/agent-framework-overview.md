# Agent framework overview

Story 3.1: choose the agent framework for Story 3.2 (planner, retriever, executor).

3.1.1 (survey): PR #203, CI 1001 passed, 6 skipped, 1 xfailed in 464.39 s.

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

## CrewAI

Checked 2026-12-26: crewai 1.15.54, MIT.
Versions and requirements are from PyPI; the rest is from reading, not tested.

| ID | Finding |
|---|---|
| D1 | Agents, tasks and Flows; `Crew(planning=True)` for planning |
| D2 | Flow state, `max_iter`, `max_execution_time`, `max_retry_limit`, guardrails |
| I1 | `LLM` class with an `ollama/` model; may need the `litellm` extra, to test |
| I2 | `litellm` extra or the OpenAI-compatible endpoint; to test |
| I3 | `Agent(mcps=[...])`, on `mcp` 1.x |
| E1 | No built-in fake model; subclass `BaseLLM` or mock the call |
| E2 | CrewAI AMP (hosted service) or OpenTelemetry |
| C1 | **Fails:** needs `mcp<2` (pinned 2.3.0) and `qdrant-client~=1.14.3` (pinned 1.19.0); also needs newer OpenTelemetry (pinned 1.44.0); Python below 3.14 |
| C2 | Core requirements include `lancedb`, `qdrant-client` and `openai`; size and memory not measured |
| H1 | MIT |
| H2 | Frequent patch releases (latest 2026-12-19); breaking-change rate not confirmed |
| H3 | Telemetry on by default; `CREWAI_DISABLE_TELEMETRY=true` turns it off |

## Microsoft Agent Framework

Checked 2026-12-26: agent-framework-core 1.29.0, MIT.
Versions and requirements are from PyPI; the rest is from reading, not tested.

| ID | Finding |
|---|---|
| D1 | `WorkflowBuilder` with executors; orchestrations in `agent-framework-orchestrations` 1.4.2 |
| D2 | Session state, checkpoints, iteration limits, approval gates, middleware |
| I1 | `agent-framework-ollama` 1.0.0b261112, still **beta** |
| I2 | `OpenAIChatClient` (`agent-framework-openai` 1.19.1) on Cloudflare's OpenAI-compatible endpoint; to test |
| I3 | `MCPStdioTool`, `MCPStreamableHTTPTool`; `mcp>=2.2.0,<3`, so pinned 2.3.0 fits |
| E1 | No prebuilt fake model; subclass the chat client |
| E2 | OpenTelemetry built in |
| C1 | No conflict found in core and Ollama requirements (PyPI); full resolve to test in 3.1.2 |
| C2 | To test in 3.1.2; use `core` and single connectors, not the `agent-framework` meta-package |
| H1 | MIT |
| H2 | Frequent releases (latest 2026-12-18); breaking-change rate not confirmed |
| H3 | Exports only when configured (from reading); to test in 3.1.2 |

Security: malicious `agent-framework` 1.26.1 and 1.26.2 were published to PyPI on
2026-11-17 and quarantined. Pin exact versions.
Source: https://www.stepsecurity.io/blog/microsoft-agent-framework-pypi-package-compromised

## AutoGen (ruled out)

AutoGen is in maintenance mode, and Microsoft points new users to Microsoft Agent Framework.
Source: https://github.com/microsoft/autogen

## Experiments for 3.1.2

Prototype LangGraph and Microsoft Agent Framework. CrewAI is not prototyped: it fails C1.

Same flow in each: a question, a search using the existing RAG retrieval, then an answer.
Each framework runs in its own virtual environment; `requirements.txt` is not changed.

| ID | Experiment | Criteria |
|---|---|---|
| X1 | Install with the current pins and run `pip check` | C1 |
| X2 | Run the flow with Ollama (llama3.2), including a tool call | D1, I1 |
| X3 | Run the flow with Cloudflare (Granite micro), including a tool call | I2 |
| X4 | Set a step limit and make the search fail | D2 |
| X5 | Test the flow with a fake model, without network access | E1 |
| X6 | Record installed size, import time and peak memory | C2 |
| X7 | List the steps in a trace and check for outgoing telemetry | E2, H3 |
| X8 | Call the MCP server's `search` tool | I3 |

## Results (3.1.2)

### X1: install with the current pins

Each framework was installed with `requirements.txt` and `torch==2.13.0+cpu` in its own
virtual environment (2026-12-26). `pip check` found no broken requirements in either.

| Framework | Packages | Result |
|---|---|---|
| LangGraph | `langgraph` 1.3.6, `langgraph-prebuilt` 1.2.0, `langchain-ollama` 1.1.0, `langchain-cloudflare` 0.4.5 | Pass |
| Agent Framework | `agent-framework-core` 1.29.0, `-ollama` 1.0.0b261112, `-openai` 1.19.1, `-orchestrations` 1.4.2 | Pass |

`langchain-ollama` 1.2.0 needs `ollama>=0.6.3` (pinned 0.6.2) and does not resolve (dry run),
so 1.1.0 is used.

### X2: the flow with Ollama (llama3.2), including a tool call

Run on 2026-12-26 with the question "What compute shape is the OCI compute instance
provisioned as?" (one run each).

| Framework | Tool calls | Answer | Result |
|---|---|---|---|
| LangGraph | 1 | VM.Standard.E2.1.Micro | Pass |
| Agent Framework | 1 | VM.Standard.E2.1.Micro | Pass |

A first question about the production vector database failed in both: the default search
is limited to `primary` documents, and that decision is mostly in `meta` notes.

### X3: the flow with Cloudflare (Granite micro), including a tool call

Run on 2026-12-26 with the X2 question (one run each, after the workarounds).

| Framework | Out of the box | With workaround | Workaround |
|---|---|---|---|
| LangGraph | Fail: tool arguments rejected as a string | Pass | Subclass overriding a private method (`_create_chat_result`) |
| Agent Framework | Fail: HTTP 400 on the request after the tool call | Pass | Public hooks `message_preparer` and `response_parser` |

Granite micro on Workers AI returns tool arguments JSON-encoded twice (seen in the Agent
Framework request), and rejects an assistant message with tool calls and no `content`.
The workarounds are in `src/eai/agents/clients/providers/cloudflare.py` (moved from `labs/agents/` in
3.1.3 as `cloudflare_fixes.py`, renamed to `cloudflare_tool_calls.py` in 3.1.6 and merged into the
provider in 3.2.6).

### X4: step limit and failing search

Run on 2026-12-26 with a fake model (`labs/agents/*_checks.py`).

| Case | LangGraph | Agent Framework |
|---|---|---|
| Step limit | `recursion_limit` (node steps): raises `GraphRecursionError` | `max_iterations` (tool rounds): one last call without tools, returns an answer, no error |
| Search fails, default | The exception reaches the caller | The model gets `Error: Function failed.` and the run continues |
| Search fails, other | `handle_tool_errors=True` sends the error to the model | Tool calls stop after 3 consecutive errors |

Both can do what D2 needs. LangGraph fails loudly by default. With Agent Framework the
caller has to check for a failed search or a reached limit, as neither raises.

### X5: fake model, without network access

| Framework | Fake | Result |
|---|---|---|
| LangGraph | Subclass of `BaseChatModel` | Pass |
| Agent Framework | Subclass of `BaseChatClient` with `FunctionInvocationLayer` | Pass |

### X6: installed size, import time and peak memory

Run on 2026-12-26 on the laptop (WSL2) with `labs/agents/measure.py`: median of 5 runs, fake
model. Size counts only packages that `requirements.txt` does not already include.

| Measure | LangGraph | Agent Framework |
|---|---|---|
| Extra packages | 9, 6.6 MiB | 7, 29.6 MiB (`openai` 18.9 MiB) |
| Alone: import time, peak memory | 7.71 s, 490 MiB | 0.55 s, 57 MiB |
| On top of the project: import time | 1.02 s | 0.56 s |
| On top of the project: memory added | 76 MiB (peak 507 MiB) | 21 MiB (peak 456 MiB) |

`langchain-core` imports `transformers` when it is installed, hence the LangGraph figures
alone. The peaks do not include the embedding and reranker models, and nothing was measured
on the VM.

### X7: trace and outgoing telemetry

Run on 2026-12-26 with a fake model (`labs/agents/*_trace.py`), default settings and no
tracing variables set.

| Measure | LangGraph | Agent Framework |
|---|---|---|
| Trace | Callback handler: nodes, model calls, tool call | Built-in OpenTelemetry spans: agent, model calls, tool call |
| Outgoing connection attempts | 0 | 0 |

The watch sees Python sockets and name lookups in the process, not native code or child
processes. No real model call was made.

### X8: the MCP server's `search` tool

Run on 2026-12-26 with llama3.2 over stdio, one run each.

| Framework | How | Tool call | Answer |
|---|---|---|---|
| LangGraph | Hand-written wrapper on the MCP SDK client | Pass | Correct (E2.1.Micro) |
| Agent Framework | Built-in `MCPStdioTool` | Pass | Wrong (A1) |

`langchain-mcp-adapters` 0.3.2 needs `mcp<2` (dry run), hence the wrapper. `MCPStdioTool`
needs `tenacity` (8.5.0, already pinned, works). llama3.2 filled optional arguments itself
through `MCPStdioTool` (an empty `doc_type`, and a `max_results` that `search` does not
have). MCP `search` does not rerank.

### X8 repeated: five runs each

| Model | LangGraph (`query` only) | Agent Framework, whole tool schema | Agent Framework, `query` only | Agent Framework, wrapper with `k` and `doc_type` |
|---|---|---|---|---|
| llama3.2 | 5 of 5 | 0 of 5 | 5 of 5 | 5 of 5 |
| Granite micro | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 |

A run counts as correct when the answer names E2.1.Micro. Some Granite answers, in both
frameworks, added "2 OCPU / 12 GB", which is wrong for that shape.

With the whole schema, llama3.2 sent empty strings for optional arguments. The server rejects
`k: ''` (reproduced with a stand-in server). No error reached the caller, and in four runs the
model then made up compute shapes and a link.

The kept version is the wrapper that offers `query`, `k` and `doc_type` and drops empty values.
llama3.2 sent only `query` to it, so the dropping was tested with the stand-in server only.

## Decision (2026-12-26)

**Microsoft Agent Framework.** It connects to the MCP server with the pinned `mcp` 2.3.0, its
Cloudflare workarounds use public hooks, and it adds less memory (21 MiB against 76 MiB).

Conditions for Story 3.2:

- Give a model only the tool arguments it needs, and drop empty values.
- Check for failed tool calls and reached step limits, as neither raises.
- Pin exact versions. The Ollama connector is still beta.

Not tested: planner, retriever and executor roles (D1, from reading only), concurrency,
checkpoints and memory on the VM.

PR #208 (the decision), CI 1001 passed, 6 skipped, 1 xfailed in 548.52 s.

## The minimal agent (3.1.3)

`src/eai/agents/search_agent.py` is one agent with one tool, `search_docs(query)`, which runs
the project's retrieval with the settings in `config.yml`. Run it with
`make agent-ask QUESTION="..."`. A failed tool call, a reached step limit, an answer without a
search and an empty answer each end in an error.
Since 3.1.5 so does a run in which every search returns nothing (an empty index or a `doc_type`
filter that matches nothing).
So does a failed model request (unreachable, timed out or an error from the API).

Since 3.1.4 the `agent:` section of `config.yml` sets the agent's model (`model_name`, unset
means `llm.model_name`) and its step limit (`max_tool_rounds`, default 3, at least 2).

PR #209, CI 1008 passed, 6 skipped, 1 xfailed in 395.68 s.

Story 3.2's own review and refactor is 3.2.6, as each story reviews its code in sub-task x.x.6.

## Agent tests and measurements (3.1.5)

Tests: the fake-model tests in `tests/agents/test_search_agent.py` cover no results, a failed
search, invalid tool calls (unknown tool, missing or non-string `query`, malformed JSON) and the
step limit. An extra tool argument is ignored.
`tests/agents/test_search_agent_live.py` runs the configured Ollama model with a fake search and
is skipped where Ollama or its model is missing (passed once locally in 61.52 s).

Two behaviour changes came out of the tests: a run whose searches all return nothing raises
`AgentError` (PR #213), and a failed tool call is reported on one line (PR #214).

Measured 2026-12-27 with `labs/agents/agent_footprint.py`: one question, five asks, one
one-off container per mode, a single run each. All 20 asks completed without an error;
the answers themselves were not checked.

| | Local agent | Local RAG query | VM agent | VM RAG query |
|---|---|---|---|---|
| Set-up | 23.7 s | 19.8 s | 76.4 s | 48.7 s |
| First ask | 73.4 s | 36.3 s | 50.8 s | 42.7 s |
| Asks 2-5, median | 12.5 s | 6.6 s | 25.7 s | 24.7 s |
| Asks 2-5, range | 12.2-13.4 s | 6.5-7.3 s | 20.0-31.1 s | 22.8-26.4 s |
| Process peak resident | 594 MiB | 781 MiB | 365 MiB | 381 MiB |
| Container memory peak | 724 MiB | 946 MiB | 471 MiB | 511 MiB |
| Container swap peak | 138 MiB | 77 MiB | 395 MiB | 360 MiB |

Local is `llama3.2` on Ollama (model memory is outside these figures). The VM is the first VM
(952 MiB RAM) with `@cf/ibm-granite/granite-4.0-h-micro` on Cloudflare, redeployed from `main`
with `mcp` running and idle.

- Locally the agent took about twice as long per ask. It calls the model twice (to search, then
  to answer). On the VM the two were close; why was not measured.
- The local memory peaks are higher for the plain query than for the agent. The cause is not
  known and one run each does not show that the agent uses less memory.
- On the VM both modes swapped heavily, so resident peaks understate what they need.
- After the redeploy `make deploy-smoke` passed (1848 chunks), and `mcp` peaked at 446 MiB with
  no OOM kill.

Done in PRs #217 to #220. Last CI: 1031 passed, 7 skipped, 1 xfailed in 420.05 s. The VM was
not redeployed after these changes.

## Open points closed (3.1.7)

- A vector database that cannot be reached at agent start-up is now one error line with exit
  code 1 (PR #222). Chroma raises `ValueError` for a refused port and for an unknown host.
  Checked locally with the Chroma container stopped.
- The one-line formatting is shared as `eai.text.one_line` (PR #223).
- On 2026-12-27 the first VM was redeployed from `main` with the 3.1.6 changes and PRs #222
  and #223. `make deploy-smoke` passed (1848 chunks, index not refreshed). `mcp` peaked at
  513 MiB with no OOM kill.
- One agent run on the VM completed and answered that the documents do not state the Python
  version for local development. This fits the known failing golden case
  `python-version-local-dev` (`notes/rag-evaluation-overview.md`).

## Open items for Story 3.2

- Planner, retriever and executor roles: not tried (from reading only).
- Give a model only the tool arguments it needs, and drop empty values.
- Check for failed tool calls and reached step limits, as the framework raises for neither.
- Pin exact versions; the Ollama connector is beta.
- Not tested: concurrency and checkpoints.
- Agent answers are not evaluated for correctness (the golden set covers the plain pipeline
  only).
- On the VM both the agent and the plain query swap heavily in a 700 MiB container.
- Unexplained: locally the plain query had a higher memory peak than the agent (one run each).
- For 3.2.6: one shared helper that builds and connects the vector database adapter, used by `agent_ask`, `rag_query` and `rag_eval`, so all three report a stopped database the same way (`rag_query` still shows a traceback).
