"""check_agents builds the agents' client and graph without a model call."""

import pytest

from eai.agents.common import AgentError
from eai.scripts.agents.check_agents import check_agents
from eai.settings import AppConfig


def config_for(provider):
    config = AppConfig()
    config.llm.provider = provider
    return config


def test_it_builds_and_names_the_client():
    assert check_agents(config_for("ollama")) == "OllamaChatClient"


def test_cloudflare_without_credentials_is_an_error(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "")

    with pytest.raises(AgentError, match="CLOUDFLARE_ACCOUNT_ID"):
        check_agents(config_for("cloudflare"))


def test_an_unsupported_provider_is_an_error():
    with pytest.raises(AgentError, match="does not support"):
        check_agents(config_for("nosuch"))
