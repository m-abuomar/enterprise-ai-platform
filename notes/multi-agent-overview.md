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
(`eai.text.answer_problem`): `AgentError` in the graph and the single agent, a tool error from the
MCP `ask` tool and one `Error:` line from `make rag-query`. `make rag-eval` is unchanged, so such
an answer counts as a failed case.

Cut-off answers: confirmed on 2026-12-29 with Granite micro. The agents sent no output limit, so
Workers AI stopped at 256 tokens with `finish_reason=length`, and the run passed. The agents now
send 512 (`MAX_TOKENS`, the plain query's limit), and `length` is an error in the graph, the single
agent and the Cloudflare provider. Ollama gets no limit; the agents check its `length` too, the
plain query does not.
