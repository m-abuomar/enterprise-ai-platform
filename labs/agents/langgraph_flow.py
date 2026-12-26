"""LangGraph prototype: a model node and a tool node, looping until the model answers.

Run from the repository root with the LangGraph virtual environment:
  PYTHONPATH=src:. ~/venvs/eai-langgraph/bin/python -m labs.agents.langgraph_flow
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from labs.agents.cloudflare_fixes import fix_response
from labs.agents.shared import (
    CLOUDFLARE_MODEL,
    INSTRUCTIONS,
    QUESTION,
    TOOL_DESCRIPTION,
    Search,
    build_search,
    cloudflare_credentials,
    parse_provider,
)


def run(
    question: str,
    search: Search,
    model,
    recursion_limit: int = 25,
    handle_tool_errors: bool = False,
    callbacks: list | None = None,
) -> list:
    """Returns every message of the run; the last one is the answer.

    Each model or tool node run counts towards recursion_limit. With handle_tool_errors a
    failed search goes back to the model; without it the exception reaches the caller.
    """

    @tool(description=TOOL_DESCRIPTION)
    def search_docs(query: str) -> str:
        return search(query)

    bound = model.bind_tools([search_docs])

    def call_model(state: MessagesState):
        return {"messages": [bound.invoke(state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("model", call_model)
    graph.add_node("tools", ToolNode([search_docs], handle_tool_errors=handle_tool_errors))
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", tools_condition)
    graph.add_edge("tools", "model")
    start = [SystemMessage(INSTRUCTIONS), HumanMessage(question)]
    config = {"recursion_limit": recursion_limit, "callbacks": callbacks}
    return graph.compile().invoke({"messages": start}, config)["messages"]


def cloudflare_class():
    from langchain_cloudflare import ChatCloudflareWorkersAI

    class FixedChatCloudflare(ChatCloudflareWorkersAI):
        # A private method of the connector: there is no public hook for the raw response.
        def _create_chat_result(self, response, *args, **kwargs):
            return super()._create_chat_result(fix_response(response), *args, **kwargs)

    return FixedChatCloudflare


def build_model(provider: str):
    if provider == "cloudflare":
        account_id, api_token = cloudflare_credentials()
        return cloudflare_class()(
            model=CLOUDFLARE_MODEL,
            cloudflare_account_id=account_id,
            cloudflare_api_token=api_token,
            temperature=0.0,
            max_tokens=512,
        )

    from langchain_ollama import ChatOllama

    from eai.settings import AppConfig, DeploymentSettings

    return ChatOllama(
        model=AppConfig.load().llm.model_name,
        base_url=DeploymentSettings().ollama_host,
        temperature=0.0,
    )


def main() -> None:
    provider = parse_provider()
    model = build_model(provider)
    print(f"PROVIDER: {provider}")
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
