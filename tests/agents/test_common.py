"""What both agents share: the client for each provider and the output limit."""

import pytest

from eai.agents.common import AgentError, build_client, model_options, output_limit
from eai.settings import AppConfig


@pytest.mark.parametrize(("provider", "limit"), [("cloudflare", 512), ("ollama", None)])
def test_output_limit_is_set_for_cloudflare_only(provider, limit):
    config = AppConfig.model_validate({"llm": {"provider": provider}})

    assert output_limit(config) == limit


@pytest.mark.parametrize(
    "agent_model, expected", [(None, "llm-model"), ("agent-model", "agent-model")]
)
def test_model_name(agent_model, expected):
    config = AppConfig()
    config.llm.model_name = "llm-model"
    config.agent.model_name = agent_model

    assert build_client(config).model == expected


def test_unknown_provider_raises():
    config = AppConfig()
    config.llm.provider = "other"

    with pytest.raises(AgentError, match="other"):
        build_client(config)


@pytest.mark.parametrize(
    "provider, class_name",
    [("ollama", "OllamaChatClient"), ("cloudflare", "OpenAIChatCompletionClient")],
)
def test_builds_the_client_for_each_provider(monkeypatch, provider, class_name):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    config = AppConfig()
    config.llm.provider = provider

    assert type(build_client(config)).__name__ == class_name


@pytest.mark.parametrize(
    "max_tokens, expected",
    [(None, {"temperature": 0}), (512, {"temperature": 0, "max_tokens": 512})],
)
def test_max_tokens_is_only_sent_when_there_is_a_limit(max_tokens, expected):
    assert model_options(0, max_tokens) == expected


def test_cloudflare_without_credentials_raises(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "")
    config = AppConfig()
    config.llm.provider = "cloudflare"

    with pytest.raises(AgentError, match="CLOUDFLARE_ACCOUNT_ID"):
        build_client(config)
