"""LangGraph checks with a fake model and no network: step limit and failing search (X4, X5).

PYTHONPATH=src:. ~/venvs/eai-langgraph/bin/python -m labs.agents.langgraph_checks
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from labs.agents.langgraph_flow import run


class FakeModel(BaseChatModel):
    """Calls search_docs for the first `tool_turns` turns, then answers with the last result."""

    tool_turns: int
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.calls += 1
        if self.calls <= self.tool_turns:
            call = {"name": "search_docs", "args": {"query": "q"}, "id": f"call-{self.calls}"}
            message = AIMessage(content="", tool_calls=[call])
        else:
            message = AIMessage(content=f"answer from: {messages[-1].content}")
        return ChatResult(generations=[ChatGeneration(message=message)])


def working_search(query: str) -> str:
    return "passage"


def failing_search(query: str) -> str:
    raise RuntimeError("search is down")


def check(name: str, search, tool_turns: int, **options) -> None:
    model = FakeModel(tool_turns=tool_turns)
    try:
        outcome = f"answer {run('q', search, model, **options)[-1].content!r}"
    except Exception as error:
        outcome = f"raised {type(error).__name__}: {str(error).splitlines()[0]}"
    print(f"{name}: model calls {model.calls}, {outcome}")


if __name__ == "__main__":
    check("normal", working_search, 1)
    check("step limit", working_search, 100, recursion_limit=6)
    check("failing search", failing_search, 1)
    check("failing search, errors handled", failing_search, 1, handle_tool_errors=True)
