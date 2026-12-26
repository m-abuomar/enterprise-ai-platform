"""Agent Framework checks with a fake model and no network: step limit and failing search.

PYTHONPATH=src:. ~/venvs/eai-agent-framework/bin/python -m labs.agents.agent_framework_checks
"""

import asyncio

from agent_framework import (
    BaseChatClient,
    ChatResponse,
    Content,
    FunctionInvocationLayer,
    Message,
)
from agent_framework.observability import ChatTelemetryLayer

from labs.agents.agent_framework_flow import run


class FakeClient(FunctionInvocationLayer, ChatTelemetryLayer, BaseChatClient):
    """Calls search_docs for the first `tool_turns` turns, then answers with the last result.

    Like a real model it cannot call a tool when tool_choice is "none".
    """

    def __init__(self, tool_turns: int, **kwargs):
        super().__init__(**kwargs)
        self.tool_turns = tool_turns
        self.calls = 0

    async def _inner_get_response(self, *, messages, stream, options, **kwargs):
        self.calls += 1
        results = [c.result for m in messages for c in m.contents if c.type == "function_result"]
        if self.calls <= self.tool_turns and str(options.get("tool_choice")) != "none":
            content = Content.from_function_call(
                call_id=f"call-{self.calls}", name="search_docs", arguments={"query": "q"}
            )
        else:
            content = Content.from_text(f"answer from: {results[-1] if results else None}")
        return ChatResponse(messages=[Message(role="assistant", contents=[content])])


def working_search(query: str) -> str:
    return "passage"


def failing_search(query: str) -> str:
    raise RuntimeError("search is down")


def check(name: str, search, tool_turns: int, **limits) -> None:
    client = FakeClient(tool_turns, function_invocation_configuration=limits or None)
    try:
        outcome = f"answer {asyncio.run(run('q', search, client)).text!r}"
    except Exception as error:
        outcome = f"raised {type(error).__name__}: {str(error).splitlines()[0]}"
    print(f"{name}: model calls {client.calls}, {outcome}")


if __name__ == "__main__":
    check("normal", working_search, 1)
    check("step limit", working_search, 100, max_iterations=3)
    check("failing search", failing_search, 1)
    check("failing search, always retried", failing_search, 100)
