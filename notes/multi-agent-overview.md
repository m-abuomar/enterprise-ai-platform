# Multi-agent overview

Story 3.2: design a planner, retriever and executor on Microsoft Agent Framework
(`agent-framework-core` 1.29.0).

3.2.1 (study): reading notes and a first design. Nothing here is tested yet.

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

## Roles (draft)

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

- Model calls per question (now 2): 2.
- Memory: not measured. The single agent peaked at 471 MiB, with 395 MiB of swap. More passages make a longer prompt.

## Decision

- Chosen option: own graph with `WorkflowBuilder`; no checkpoints in the first version.
- Reason: fixed order, a retriever without a model and no new package.
- Agreed on 2026-12-28; to be confirmed by the 3.2.2 lab.

## To try in 3.2.2

- Run the three executors with a fake model.
- Get a valid plan from llama3.2 and Granite micro.
- Test an invalid plan, a failed search and empty results.
- Compare answers, prompt length, time and memory with the single agent.
