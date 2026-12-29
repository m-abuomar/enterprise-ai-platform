"""The agents' client for a local Ollama model."""

from agent_framework import BaseChatClient
from agent_framework.ollama import OllamaChatClient
from ollama import AsyncClient

from eai.agents.clients.base import AGENT_CLIENTS, AgentClientProvider
from eai.settings import AppConfig, DeploymentSettings


@AGENT_CLIENTS.register("ollama")
class OllamaAgentClient(AgentClientProvider):
    def build(self, config: AppConfig, model: str) -> BaseChatClient:
        host = DeploymentSettings().ollama_host
        return OllamaChatClient(model=model, client=AsyncClient(host, timeout=config.llm.timeout))
