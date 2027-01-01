import pytest

from eai.agents.common import AgentError
from eai.scripts.agents import agent_ask
from eai.settings import AppConfig
from eai.vector_db import connect


class UnreachableAdapter:
    def connect(self):
        raise ValueError("Could not connect to a Chroma server.\nAre you sure it is running?")


def test_a_stopped_database_is_reported_as_one_error_line(monkeypatch):
    monkeypatch.setattr(agent_ask.AppConfig, "load", lambda: AppConfig())
    monkeypatch.setattr(connect, "get_embedding_provider_from_config", lambda config: "embedder")
    monkeypatch.setattr(
        connect, "get_adapter_from_config", lambda *args, **kwargs: UnreachableAdapter()
    )

    with pytest.raises(SystemExit) as excinfo:
        agent_ask.main(["--question", "q"])

    assert excinfo.value.code == (
        "Error: could not connect to the chroma vector database "
        "(ValueError: Could not connect to a Chroma server. Are you sure it is running?). "
        "Is the stack running? Start it with `make up`."
    )


@pytest.mark.parametrize(("provider", "limit"), [("cloudflare", 512), ("ollama", None)])
def test_the_answer_is_printed_and_the_output_limit_passed_on(monkeypatch, capsys, provider, limit):
    config = AppConfig.model_validate({"llm": {"provider": provider}})
    seen = {}

    class Adapter:
        def connect(self):
            pass

    async def ask(*args, **kwargs):
        seen.update(kwargs)
        return "answer"

    monkeypatch.setattr(agent_ask.AppConfig, "load", lambda: config)
    monkeypatch.setattr(connect, "get_embedding_provider_from_config", lambda config: None)
    monkeypatch.setattr(connect, "get_adapter_from_config", lambda *args, **kwargs: Adapter())
    monkeypatch.setattr(agent_ask, "build_client", lambda config: None)
    monkeypatch.setattr(agent_ask, "build_search", lambda adapter, config: None)
    monkeypatch.setattr(agent_ask, "ask_agent", ask)

    agent_ask.main(["--question", "q"])

    assert capsys.readouterr().out == "answer\n"
    assert seen["max_tokens"] == limit


def test_an_agent_error_exits_with_one_line(monkeypatch):
    class Adapter:
        def connect(self):
            pass

    async def ask(*args, **kwargs):
        raise AgentError("The agent answered without searching.")

    monkeypatch.setattr(agent_ask.AppConfig, "load", lambda: AppConfig())
    monkeypatch.setattr(connect, "get_embedding_provider_from_config", lambda config: None)
    monkeypatch.setattr(connect, "get_adapter_from_config", lambda *args, **kwargs: Adapter())
    monkeypatch.setattr(agent_ask, "build_client", lambda config: None)
    monkeypatch.setattr(agent_ask, "build_search", lambda adapter, config: None)
    monkeypatch.setattr(agent_ask, "ask_agent", ask)

    with pytest.raises(SystemExit) as excinfo:
        agent_ask.main(["--question", "q"])

    assert excinfo.value.code == "Error: The agent answered without searching."
