"""LangGraph prototype: a model node and a tool node, looping until the model answers.

Run from the repository root with the LangGraph virtual environment:
  PYTHONPATH=src:. ~/venvs/eai-langgraph/bin/python -m labs.agents.langgraph_flow
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from labs.agents.shared import INSTRUCTIONS, QUESTION, TOOL_DESCRIPTION, Search, build_search


def run(question: str, search: Search, model) -> list:
    """Returns every message of the run; the last one is the answer."""

    @tool(description=TOOL_DESCRIPTION)
    def search_docs(query: str) -> str:
        return search(query)

    bound = model.bind_tools([search_docs])

    def call_model(state: MessagesState):
        return {"messages": [bound.invoke(state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("model", call_model)
    graph.add_node("tools", ToolNode([search_docs]))
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", tools_condition)
    graph.add_edge("tools", "model")
    start = [SystemMessage(INSTRUCTIONS), HumanMessage(question)]
    return graph.compile().invoke({"messages": start})["messages"]


def main() -> None:
    from langchain_ollama import ChatOllama

    from eai.settings import AppConfig, DeploymentSettings

    model = ChatOllama(
        model=AppConfig.load().llm.model_name,
        base_url=DeploymentSettings().ollama_host,
        temperature=0.0,
    )
    messages = run(QUESTION, build_search(), model)
    calls = [call for m in messages for call in getattr(m, "tool_calls", [])]
    for call in calls:
        print(f"TOOL CALL: {call['name']} {call['args']}")
    for m in messages:
        if m.type == "tool":
            print(f"TOOL RESULT ({len(m.content)} characters): {m.content[:200]!r}")
    print(f"TOOL CALLS: {len(calls)}")
    print(f"ANSWER: {messages[-1].content}")


if __name__ == "__main__":
    main()
