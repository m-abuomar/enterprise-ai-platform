"""LangGraph: the steps of one run, and any outgoing connections (X7). Uses the fake model.

PYTHONPATH=src:. ~/venvs/eai-langgraph/bin/python -m labs.agents.langgraph_trace
"""

from labs.agents import network_watch


def main() -> None:
    network_watch.start()

    from langchain_cloudflare import ChatCloudflareWorkersAI  # noqa: F401
    from langchain_core.callbacks import BaseCallbackHandler

    from labs.agents.langgraph_checks import FakeModel, working_search
    from labs.agents.langgraph_flow import run

    class Steps(BaseCallbackHandler):
        def on_chain_start(self, serialized, inputs, **kwargs):
            if kwargs.get("name") in ("model", "tools"):
                print(f"STEP node {kwargs['name']}")

        def on_chat_model_start(self, serialized, messages, **kwargs):
            print(f"STEP model call with {len(messages[0])} messages")

        def on_tool_start(self, serialized, input_str, **kwargs):
            print(f"STEP tool {serialized['name']} {input_str}")

    run("q", working_search, FakeModel(tool_turns=1), callbacks=[Steps()])
    network_watch.report()


if __name__ == "__main__":
    main()
