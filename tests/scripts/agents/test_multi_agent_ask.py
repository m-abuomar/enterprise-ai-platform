import logging
from contextlib import asynccontextmanager

import pytest

from eai.agents import common
from eai.agents.common import AgentError
from eai.scripts.agents import multi_agent_ask
from eai.settings import AppConfig
from eai.vector_db import connect


class Adapter:
    def __init__(self, error: Exception | None = None):
        self.error = error

    def connect(self):
        if self.error:
            raise self.error


def patch(monkeypatch, adapter, outcome="answer"):
    async def ask(*args, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(multi_agent_ask.AppConfig, "load", lambda: AppConfig())
    monkeypatch.setattr(connect, "get_embedding_provider_from_config", lambda config: None)
    monkeypatch.setattr(connect, "get_adapter_from_config", lambda *args, **kwargs: adapter)
    monkeypatch.setattr(multi_agent_ask, "build_client", lambda config: None)
    monkeypatch.setattr(common, "build_retrieve", lambda adapter, config: None)
    monkeypatch.setattr(multi_agent_ask, "ask_multi_agent", ask)


def test_prints_the_answer(monkeypatch, capsys):
    patch(monkeypatch, Adapter())

    multi_agent_ask.main(["--question", "q"])

    assert capsys.readouterr().out == "answer\n"


def test_agent_error_exits_with_one_line(monkeypatch):
    patch(monkeypatch, Adapter(), AgentError("The executor returned an empty answer."))

    with pytest.raises(SystemExit, match="^Error: The executor returned an empty answer.$"):
        multi_agent_ask.main(["--question", "q"])


def test_unreachable_database_exits_with_one_line(monkeypatch):
    patch(monkeypatch, Adapter(ValueError("Could not\n connect")))

    with pytest.raises(SystemExit, match="ValueError: Could not connect"):
        multi_agent_ask.main(["--question", "q"])


@pytest.mark.parametrize(("provider", "limit"), [("cloudflare", 512), ("ollama", None)])
def test_the_output_limit_is_passed_on(monkeypatch, provider, limit):
    patch(monkeypatch, Adapter())
    config = AppConfig.model_validate({"llm": {"provider": provider}})
    seen = {}

    async def ask(*args, **kwargs):
        seen.update(kwargs)
        return "answer"

    monkeypatch.setattr(multi_agent_ask.AppConfig, "load", lambda: config)
    monkeypatch.setattr(multi_agent_ask, "ask_multi_agent", ask)

    multi_agent_ask.main(["--question", "q"])

    assert seen["max_tokens"] == limit


def test_through_mcp_no_database_is_connected(monkeypatch, capsys):
    patch(monkeypatch, Adapter(ValueError("must not connect")))
    config = AppConfig.model_validate({"agent": {"retrieval": "mcp"}})
    monkeypatch.setattr(multi_agent_ask.AppConfig, "load", lambda: config)
    opened = []

    @asynccontextmanager
    async def open_retrieve(config, adapter):
        opened.append(adapter)
        yield None

    monkeypatch.setattr(multi_agent_ask, "open_retrieve", open_retrieve)

    multi_agent_ask.main(["--question", "q"])

    assert capsys.readouterr().out == "answer\n"
    assert opened == [None]


def test_the_retrieval_option_wins_over_the_config(monkeypatch, capsys):
    patch(monkeypatch, Adapter(ValueError("must not connect")))
    seen = []

    @asynccontextmanager
    async def open_retrieve(config, adapter):
        seen.append((config.agent.retrieval, adapter))
        yield None

    monkeypatch.setattr(multi_agent_ask, "open_retrieve", open_retrieve)

    multi_agent_ask.main(["--question", "q", "--retrieval", "mcp"])

    assert capsys.readouterr().out == "answer\n"
    assert seen == [("mcp", None)]


def test_an_unreachable_mcp_server_exits_with_one_line(monkeypatch):
    patch(monkeypatch, Adapter())

    @asynccontextmanager
    async def open_retrieve(config, adapter):
        raise AgentError("The MCP server could not be used.")
        yield

    monkeypatch.setattr(multi_agent_ask, "open_retrieve", open_retrieve)

    with pytest.raises(SystemExit, match="^Error: The MCP server could not be used.$"):
        multi_agent_ask.main(["--question", "q", "--retrieval", "mcp"])


def test_framework_warnings_do_not_add_lines_to_the_output(monkeypatch):
    patch(monkeypatch, Adapter())
    logger = logging.getLogger("agent_framework")
    monkeypatch.setattr(logger, "level", logging.NOTSET)

    multi_agent_ask.main(["--question", "q"])

    assert logger.level == logging.ERROR
