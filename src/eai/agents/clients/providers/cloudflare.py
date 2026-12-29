"""The agents' client for Cloudflare Workers AI (its OpenAI-compatible API)."""

from agent_framework import BaseChatClient
from agent_framework.openai import OpenAIChatCompletionClient
from openai import AsyncOpenAI

from eai.agents.clients.base import AGENT_CLIENTS, AgentClientProvider
from eai.agents.clients.cloudflare_tool_calls import add_missing_content, fix_tool_arguments
from eai.agents.common import AgentError
from eai.llm.providers.cloudflare import API_BASE, MAX_TOKENS
from eai.settings import AppConfig, DeploymentSettings


@AGENT_CLIENTS.register("cloudflare")
class CloudflareAgentClient(AgentClientProvider):
    def build(self, config: AppConfig, model: str) -> BaseChatClient:
        settings = DeploymentSettings()
        account_id = settings.cloudflare_account_id
        api_token = settings.cloudflare_api_token
        if not account_id or not api_token:
            raise AgentError("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.")
        return OpenAIChatCompletionClient(
            model=model,
            async_client=AsyncOpenAI(
                api_key=api_token,
                base_url=f"{API_BASE}/accounts/{account_id}/ai/v1",
                timeout=config.llm.timeout,
            ),
            message_preparer=add_missing_content,
            response_parser=fix_tool_arguments,
        )

    def output_limit(self, config: AppConfig) -> int | None:
        return MAX_TOKENS
