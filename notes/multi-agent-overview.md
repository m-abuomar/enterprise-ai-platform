# Multi-agent overview

Story 3.2: design a planner, retriever and executor on Microsoft Agent Framework
(`agent-framework-core` 1.29.0).

3.2.1 (study): reading notes and a first design.
3.2.2 (lab): the design tried with `labs/agents/multi_agent_prototype.py` (see Lab results).

## Sources

- https://learn.microsoft.com/en-us/agent-framework/journey/workflows
- https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/executors
- https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/edges
- https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/state
- https://learn.microsoft.com/en-us/agent-framework/workflows/checkpoints
- https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/

## Workflow building blocks

- Executor: a processing node (an `Executor` subclass, an `@executor` function or an agent) that receives typed messages, does work and sends outputs through the workflow context.
- Edge: a type-checked, one-way connection set up with `WorkflowBuilder` that routes messages between executors (direct, conditional, switch-case, fan-out or fan-in).
- State: data that executors write with `ctx.set_state()` and read with `ctx.get_state()`, so later executors can use it.
- Checkpoint: an opt-in snapshot taken between supersteps (executor states, pending messages, shared state) used to resume a run; it needs a checkpoint storage.

## Orchestration options

| Option | Who decides the next step | Model calls | Fit for this project |
|---|---|---|---|
| Own graph (`WorkflowBuilder`) | Code: edges, conditions and switch-case | Only the executors that use a model | Best: fixed order, retriever without a model |
| Sequential | The order set at build time | One per agent | Possible, but no retry loop |
| Handoff | The active agent, through a tool call | Varies | Poor: made for triage and routing |
| Group chat | A selector function or a manager agent | One per turn, plus any manager calls | Poor: made for discussion and review |
| Magentic | A manager agent that tracks progress and replans | Most: manager calls every round | Too heavy for the VM |

## Roles

| Role | Input | Output | Uses a model | Tools |
|---|---|---|---|---|
| Planner | The question | 1 to 3 search queries | Yes (call 1) | None |
| Retriever | The search queries | Ranked passages with sources, duplicates removed | No | None; calls the existing retrieval |
| Executor | The question and the passages | An answer from the passages only, naming the sources | Yes (call 2) | None |

## Limits and errors

- Step limit: at most 3 queries, one pass, no retry loop.
- Failed search or tool call: the run ends with `AgentError`; if every search returns nothing, the same.
- Empty or invalid plan: the run ends with `AgentError`.
- Model request fails: the run ends with `AgentError` on one line.

## Cost on the VM

- Model calls per question: 2, the same as the single agent.
- Memory on the VM: not measured. The single agent peaked at 471 MiB there, with 395 MiB of swap.

## Decision

- Chosen option: own graph with `WorkflowBuilder`; no checkpoints in the first version.
- Reason: fixed order, a retriever without a model and no new package.
- Agreed on 2026-12-28; confirmed by the 3.2.2 lab with one change: the planner is given a
  fixed response format, `{"queries": [...]}`, and its reply is still validated.

## Lab results (3.2.2)

Run locally on 2026-12-28.

### Fake model

| Case | Result | Model calls |
|---|---|---|
| Valid plan | Answer | 2 |
| Plan is not JSON, or has 4 queries | `AgentError` | 1 |
| Failed search, empty results | `AgentError` | 1 |
| Empty answer | `AgentError` | 2 |
| Model request fails | `AgentError` | 1 |
| Step limit of 2 (the graph needs 3) | `AgentError` | 1 |

### Plan format

With the prompt alone, llama3.2 returned 2 invalid plans out of 2: both were in code fences, and
one tried to answer the question. With the response format, every plan it returned was valid.

### Real models

Three golden set questions, one run each. "Correct" means the answer has the golden keyphrases.
Tokens are input tokens for both model calls.

| Model | Question | Graph | Single agent |
|---|---|---|---|
| llama3.2 | Files owned by root | `chown`, no "root"; 47.2 s, 697 | correct; 46.8 s, 820 |
| llama3.2 | venv in Dev Container | correct; 31.3 s, 936 | correct; 23.5 s, 831 |
| llama3.2 | Supervised vs unsupervised | correct; 15.5 s, 683 | correct; 37.6 s, 844 |
| Granite micro | Files owned by root | "no answer in the passages"; 22.7 s, 956 | correct; 18.2 s, 1017 |
| Granite micro | venv in Dev Container | correct; 11.6 s, 823 | correct; 6.7 s, 1027 |
| Granite micro | Supervised vs unsupervised | correct; 17.1 s, 708 | cut off mid-sentence; 12.2 s, 1040 |

- Both used 2 model calls for every answered question.
- The graph did not answer better than the single agent on these questions.
- Times come from single runs and vary too much to compare.
- Container memory peak: graph 851 MiB and single agent 895 MiB with llama3.2, 760 and 829 MiB
  with Granite micro. Ollama runs outside the container and is not included.
- In an earlier llama3.2 graph run, Ollama closed the connection on 2 of 3 planner calls. Both
  ended in `AgentError`. It did not recur and the cause is not known.

## Open points for the build

- Granite micro, "Files owned by root": not checked whether the retriever missed the passage or
  the executor overlooked it.
- The retriever keeps every passage from every query (6 to 14 seen), without ranking them again
  against the question.
- The agent client sets no output limit, and a cut-off answer passes the run checks. The likely
  cause is the Workers AI default; not checked.

## Build (3.2.3)

- `src/eai/agents/multi_agent.py` has the planner and the retriever; `plan_and_retrieve` returns
  the passages of each query. The executor is not built yet.
- `Research.passages` is the list of all steps with duplicates removed.
- A query that finds nothing is accepted when another query finds passages.

## Build (3.2.4)

- The executor answers from `Research.passages` with the `llm.prompt` template, as the plain query
  and the MCP `ask` tool do, not with the lab prototype's instructions. The retriever now sends
  `Research` to it. The lab results above used the prototype's prompt.
- `ask_multi_agent` replaces `plan_and_retrieve` and returns the answer.
- Command: `make multi-agent-ask QUESTION="..."` (`eai.scripts.multi_agent_ask`).
- `agent.max_queries` (1 to 3, default 3) sets the planner's limit, in its instructions and in the
  response format. The workflow step count stays fixed in code, because the graph has a fixed shape.
- A cut-off answer still passes the checks (see Open points for the build).

First real runs (2026-12-28, llama3.2, "Git commands leave files owned by root"):

- `make multi-agent-ask` answered with only a file name; no check caught it. Cause not known.
- A second run gave the cause but not the `chown` fix. A direct model call with the same 7
  passages gave the same answer.
- A single search with the question (5 passages) gave the cause and the fix.
- The three planned queries were all about changing file ownership.

## Test and debug (3.2.5)

The question is now searched first and the planner adds up to 2 queries. `agent.max_queries`
counts the question; at 1 the planner makes no model call. The Roles table and Limits above are
the 3.2.1 design.

Tried before the change on 2026-12-29 (llama3.2), 9 golden set cases, 2 runs each:

| Searches | Answers with the golden keyphrases, of 18 |
|---|---|
| 3 planned queries (before) | 9 |
| 2 planned queries, then the question | 12 |
| The question, then 2 planned queries | 14 |

- Every variant retrieved the expected evidence in 16 of 18; the other 2 are the known failing
  `python-version-local-dev`.
- "Files owned by root": the `chown` passage was retrieved before the change too. The executor
  left it out, so lost retrieval was not the cause. The order of the passages changes the answer.
- 2 planned queries without the question answered with only a file name, so fewer queries alone
  did not fix it.
- `why-rag-exists` failed in every variant.
- Passages are still not ranked again against the question.

An answer that was only a file name passed every run check (seen twice with llama3.2: the first
real run, and 2 planned queries without the question). An answer that is empty, or names files
(`.md`, `.txt`, `.pdf`, `.docx`) and nothing else but words such as "source", is now an error
(`eai.llm.answer_check.answer_problem`): `AgentError` in the graph and the single agent, a tool error from the
MCP `ask` tool and one `Error:` line from `make rag-query`. `make rag-eval` is unchanged, so such
an answer counts as a failed case.

Cut-off answers: confirmed on 2026-12-29 with Granite micro. The agents sent no output limit, so
Workers AI stopped at 256 tokens with `finish_reason=length`, and the run passed. The agents now
send `llm.max_tokens` (default 512, the plain query's limit), and `length` is an error in the graph, the single
agent and the Cloudflare provider. Ollama gets no limit; the agents check its `length` too, the
plain query does not.

### Broken on purpose (llama3.2, local, 2026-12-29)

`make multi-agent-ask` or its module, after PR #231. Each gave one `Error:` line, a non-zero exit
and no traceback.

| Failure | How | Result |
|---|---|---|
| Database stopped | `docker compose stop chroma` | could not connect to the chroma vector database |
| Model unreachable | `OLLAMA_HOST` set to a closed port | the model request failed (`ConnectionError`) |
| Empty index | temporary empty collection | the search returned nothing |
| Unknown provider | `EAI_LLM_PROVIDER=nosuch` | the agent does not support the provider |

A bad plan was not forced with a real model; the fake-model tests cover it.

### Against the single agent (local, 2026-12-29)

One run each, after PR #231 and before #232 and #233. Time is inside a fresh app container; memory
is that container's cgroup peak and does not include Ollama.

| | Single agent | Graph |
|---|---|---|
| llama3.2, time | 55 to 74 s | 55 to 57 s |
| Granite micro, time | 29 to 38 s | 33 to 37 s |
| Peak memory, both models | 581 to 624 MiB | 594 to 627 MiB |

Questions: "Git commands leave files owned by root", "Should I create a venv inside the Dev
Container?" and "What is the difference between supervised and unsupervised learning?".

- llama3.2 single agent left out the `chown` command; the graph and Granite micro gave it.
- Granite micro's supervised answer was cut off in both (fixed in #233).
- Granite micro answered "Files owned by root" through the graph; in the 3.2.2 lab it did not.

### VM (Granite micro, 2026-12-29)

`main` after PR #233 deployed; smoke test passed (1848 chunks, index not refreshed). One question,
"Git commands leave files owned by root", one run each, with the MCP server running. Each run is a
new app container, so the time includes its start and model loading.

| | Plain query | Single agent | Graph |
|---|---|---|---|
| Wall time | 168 s | 208 s | 227 s |
| Peak RAM | 498 MiB | 535 MiB | 541 MiB |
| Peak swap | 375 MiB | 371 MiB | 402 MiB |
| OOM kills | 0 | 0 | 0 |
| `chown` command in the answer | no | yes | yes |

The MCP `ask` tool was not called on the VM.

### Not fixed, with reasons

- `why-rag-exists` fails the golden keyphrases in every query variant: cause not looked into.
- The plain query on the VM left out the `chown` command: one run, answer quality, not looked into.
- Passages from several queries are not ranked again against the question: no golden case showed a
  gain from it.
- Agent and graph answers are not evaluated for correctness: needs the graph in `rag-eval` (3.2.6).
- Ollama disconnected on 2 planner calls in one lab run: cause unknown, not seen in these runs.
- A stopped database still gives a traceback in `rag_query`: error handling is 3.2.6.
- Configuration load and embedding setup are outside the `try` in the ask commands, so a failure
  there would show a traceback (from reading the code, not tried): 3.2.6.
- The plain query with Ollama does not check for a cut-off answer: the agents set no limit for
  Ollama either, and no cut-off was seen.

## Leads for 3.2.6

- One helper to build and connect the adapter in `agent_ask`, `multi_agent_ask`, `rag_query` and
  `rag_eval`; keep the `make up` hint of `rag_eval`.
- Use `one_line` for errors in `rag_eval` connect, the MCP client's final error and the MCP server
  tools and resources (clients see the change), optionally the `check_*` scripts.
- Move `agent_ask.py` and `multi_agent_ask.py` to `src/eai/scripts/agents/`; update the Makefile
  and move their tests.
- Make the output limit a setting, `llm.max_tokens` (Cloudflare only, default 512), and name it in
  the cut-off error.
- A live test of the graph with a real model and a fake search.
- Run the golden set through the graph with `rag-eval`; the graph has to return its passages.

## Review and refactor (3.2.6)

The sections above record 3.2.1 to 3.2.5 as they were. This one records what changed after them.

### Changed

- Both agents share `eai.agents.common`. The agent model clients are plugins in
  `eai.agents.clients.providers`.
- `agent_ask`, `multi_agent_ask`, `rag_query` and `rag_eval` connect to the vector database
  through one helper (`eai.vector_db.connect`) and report a stopped database on one line. The hint
  says `make up`, which is the local command; on the VM it is `make deploy-up`.
- Setup failures and a failed `rag_query` are one `Error:` line.
- `llm.max_tokens` (default 512, used by Cloudflare only) is a setting. Every model client has one
  default timeout of 120 s.
- `rag-eval --pipeline plain|agent|graph` runs the golden set through any of the three.
- The ask scripts are in `eai.scripts.agents`, and the test files follow the `src` folders and file
  names.

This closes the output limit, stopped database and setup error points above, and the missing
evaluation of agent and graph answers.

### Golden set through the three pipelines (llama3.2, local, 2026-12-30)

One run each at k=15, 9 cases.

| Pipeline | Pass | Fail | Xfail | Xpass | Time |
|---|---|---|---|---|---|
| Plain query | 7 | 0 | 2 | 0 | 4 min |
| Single agent | 6 | 1 | 1 | 1 | 5 min |
| Graph (second run) | 6 | 1 | 1 | 1 | 3.5 min |

The first graph run had 4 errors, "Server disconnected without sending a response", from Ollama.
The cause is not known. The second run and the baseline runs had none.

### Baselines (llama3.2, local, 2026-12-30)

3 runs each at k=5: `eval/baselines/agent.json` and `graph.json`.

| | Single agent | Graph |
|---|---|---|
| Pass, fail, xfail, xpass | 5, 2, 2, 0 | 6, 1, 1, 1 |
| Keyphrase | 0.76 | 0.86 |
| MRR | 0.93 | 0.81 |
| Hit@5 and Recall@5 | 1.00 | 1.00 |
| Flaky cases | `venv-in-dev-container`, `extra-hosts-host-gateway` | none |

- Agent failures: `self-attention` (0 of 3 runs) and `venv-in-dev-container` (1 of 3, the expected
  keyphrase is "redundant").
- Graph failure: `why-rag-exists` (the answer leaves out "request time").
- The known failing marker on `extra_hosts` stays: it describes the plain query.

### Not fixed, with reasons

- The plain query with Ollama does not check for a cut-off answer: none has been seen.
- A bad plan was not forced with a real model: it is hard to force, and fake-model tests cover it.
- The graph's step count (`_MAX_SUPERSTEPS = 3`) stays in code: the graph has a fixed shape.
- The shell scripts are mostly untested; a test checks the project imports inside them.
- The `__main__` line of the ask scripts is not covered.
- There is no real-model agent test on Cloudflare.
- The generation quality tests cover the plain query only; `rag-eval` covers the agent and the graph.
- Passages from several queries are still not ranked again against the question.

### VM after the refactor (Granite micro, 2026-12-31)

`main` after PR #247 deployed; the smoke test passed (1848 chunks, index not refreshed). One MCP
`ask`, "Git commands leave files owned by root", from the laptop through an SSH tunnel: the answer
gave the `chown` command, in 3 min 18 s (one run).

## Leads for 3.2.7

### Split the `base.py` files that mix jobs

One PR per package, keeping the `base.py` names and splitting the related tests to match. What does
not fit goes to a later story.

- `loaders` first (the strongest case): document type, folder loading, ingestion summary and
  `doc_type` rules.
- `llm`: prompt formatting.
- `chunking`: `Chunk` and its ID apart from the strategy.
- Optionally `vector_db`: `reconcile_source_chunks`.

### Bugs (from reading the code)

- `chunking.strategy: semantic` cannot be built from the config: it is passed `chunk_size` and
  `chunk_overlap`, which it does not accept, and no embedder. Add a config test.
- The semantic strategy's `embed_query` calls `.tolist()` on a list.

### Share

- One builder for the embedder, adapter and model provider of the MCP `build_context`, `rag_query`
  and `rag_eval`.
- `Chunk` is rebuilt from metadata both in `rag/query.py` and in the Chroma adapter.
- The MCP `tools.py` and `resources.py` each have their own error wrapper and `doc_type` check.
- The load and chunk loop is repeated in `compare_vector_dbs` and twice in
  `measure_chunking_and_batching`.
- One source each for `capstone_docs`, the retrieval modes and the `doc_type` values.

### Consistency

- The `check_*` scripts and `check_persistence` read the environment with their own defaults
  instead of `DeploymentSettings`.
- `measure_chunking_and_batching` loads `notes` relative to the current folder, not `NOTES_DIR`.
- `query()` defaults to `k=5` in Chroma and `k=3` elsewhere.
- The evaluation modules import `REPO_ROOT` through `golden_set` instead of `repo_paths`.

### Also

- CI: the production image build and the `ruff check` steps.
- Coverage: `measure_chunking_and_batching` 19%, `compare_vector_dbs` 23%, `check_persistence` 27%.
- The unexpected pass of a known failing case in generation quality: do not remove the marker on
  one run.

## Outcomes (3.2.7)

Every open item has one of two outcomes: fixed (with the pull request) or accepted (with the reason).

| Item | Outcome |
|---|---|
| Split `loaders/base.py` by job | Fixed, #250 |
| Move prompt formatting out of `llm/base.py` | Fixed, #251 |
| Move `Chunk` and its ID out of `chunking/base.py` | Fixed, #252; `Chunk.from_text` added, #253 and #256 |
| Move `reconcile_source_chunks` out of `vector_db/base.py` | Fixed, #258 |
| The semantic strategy's `embed_query` fails | Fixed, #254 |
| The semantic strategy cannot be built from the config | Fixed, #255; the other plugins and the adapters are built the same way, #257 |
| One builder for the embedder, adapter and model provider | Accepted, no new builder: `connect_from_config` and `from_config` (#257) cover the repeated code, and the MCP set-up keeps its own timed steps |
| `Chunk` rebuilt from metadata in two places | Fixed, #259 |
| Two MCP error wrappers and `doc_type` checks | Fixed, #259 |
| Repeated load and chunk loops | Fixed, #259 |
| One source for the collection name, retrieval modes and `doc_type` values | Fixed, #260; `labs/mcp/server/prototype.py` keeps its own, as an older lab |
| Evaluation modules import `REPO_ROOT` through `golden_set` | Fixed, #260 |
| `measure_chunking_and_batching` loads `notes` from the current folder | Fixed, #261 |
| `check_*` scripts read the environment themselves | Fixed, #262 |
| Different `k` defaults | Fixed, #263: 5 everywhere; `compare_vector_dbs` keeps its own 3 |
| CI: ruff and the production image build | Fixed, #264 |
| Low coverage in three scripts | Fixed, #265: 19% to 96% (`measure_chunking_and_batching`), 23% to 94% (`compare_vector_dbs`), 27% to 93% (`check_persistence`) |
| Unexpected pass of a known failing generation case | Accepted: the marker stays, as one pass does not show it is fixed |
| PR #249 CI took 2753.96 s | Accepted: the next run on `main` took 540.30 s |
| VM index not refreshed since the 3.2.6 deployment | Accepted: the smoke test and one `ask` passed on the existing 1848 chunks |

The items under "Not fixed, with reasons" for 3.2.5 and 3.2.6 stay accepted. The placeholder
pgvector password and authentication in front of the MCP server were assigned to the security
stage by earlier stories and are not Story 3.2 items.

### Check after 3.2.7 (2027-01-01)

`main` after PR #265. Locally `make smoke` passed (1959 chunks, Ollama llama3.2). VM 1 was
redeployed and `make deploy-smoke` passed (1848 chunks, Cloudflare Granite micro, 651 MB of memory
available). One MCP `ask`, "Git commands leave files owned by root", gave the `chown` command with
`dev-environment.md` as a source (one run, not timed).
