"""Tests for src/eai/agents/clients/base.py."""

import pytest

from eai.agents.clients.base import AGENT_CLIENTS, AgentClientProvider
from eai.settings import AppConfig


class NoLimitClient(AgentClientProvider):
    def build(self, config, model):
        return model


def test_a_provider_without_build_cannot_be_created():
    class Incomplete(AgentClientProvider):
        pass

    with pytest.raises(TypeError, match="build"):
        Incomplete()


def test_a_provider_has_no_output_limit_by_default():
    assert NoLimitClient().output_limit(AppConfig()) is None


def test_the_registry_holds_the_two_providers_under_their_names():
    assert sorted(AGENT_CLIENTS.names()) == ["cloudflare", "ollama"]
    for name, provider in AGENT_CLIENTS.items():
        assert issubclass(provider, AgentClientProvider)
        assert provider.name == name
