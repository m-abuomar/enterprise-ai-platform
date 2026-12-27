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

- Executor:
- Edge:
- State:
- Checkpoint:

## Orchestration options

| Option | Who decides the next step | Model calls | Fit for this project |
|---|---|---|---|
| Own graph (`WorkflowBuilder`) | | | |
| Sequential | | | |
| Handoff | | | |
| Group chat | | | |
| Magentic | | | |

## Roles (draft)

| Role | Input | Output | Uses a model | Tools |
|---|---|---|---|---|
| Planner | | | | |
| Retriever | | | | |
| Executor | | | | |

## Limits and errors

- Step limit:
- Failed search or tool call:
- Empty or invalid plan:
- Model request fails:

## Cost on the VM

- Model calls per question (now 2):
- Memory:

## Decision (draft)

- Chosen option:
- Reason:

## To try in 3.2.2

-
