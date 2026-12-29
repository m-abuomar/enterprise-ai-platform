"""The interface and registry of the agents' model clients.

One plugin per llm.provider, each a module in eai.agents.clients.providers. These are separate
from eai.llm.providers (the plain query), so that eai.llm does not depend on Agent Framework.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from eai.registry import Registry

if TYPE_CHECKING:
    from agent_framework import BaseChatClient

    from eai.settings import AppConfig


class AgentClientProvider(ABC):
    """Builds the chat client the agents use with one LLM provider."""

    name: str

    @abstractmethod
    def build(self, config: AppConfig, model: str) -> BaseChatClient:
        """A client for model, or AgentError when it cannot be built."""

    def output_limit(self, config: AppConfig) -> int | None:
        """The most tokens one reply may have; None leaves the provider's default."""
        return None


# Filled on the first lookup, which imports the plugin modules (see eai.registry).
AGENT_CLIENTS: Registry[type[AgentClientProvider]] = Registry(
    "agent client", set_name=True, plugins="eai.agents.clients.providers"
)
