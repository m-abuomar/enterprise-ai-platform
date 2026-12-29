"""Tests for src/eai/agents/clients/providers/cloudflare.py."""

import pytest

from eai.agents.clients.providers.cloudflare import CloudflareAgentClient
from eai.agents.common import AgentError
from eai.llm.providers.cloudflare import MAX_TOKENS
from eai.settings import AppConfig


def test_builds_a_client_for_the_account_and_timeout(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    config = AppConfig.model_validate({"llm": {"timeout": 7}})

    client = CloudflareAgentClient().build(config, "a-model")

    assert client.model == "a-model"
    assert str(client.client.base_url).endswith("/accounts/account/ai/v1/")
    assert client.client.timeout == 7


@pytest.mark.parametrize("missing", ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"])
def test_a_missing_credential_raises(monkeypatch, missing):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")
    monkeypatch.setenv(missing, "")

    with pytest.raises(AgentError, match="CLOUDFLARE_ACCOUNT_ID"):
        CloudflareAgentClient().build(AppConfig(), "a-model")


def test_has_an_output_limit():
    assert CloudflareAgentClient().output_limit(AppConfig()) == MAX_TOKENS
