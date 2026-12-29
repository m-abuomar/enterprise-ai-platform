"""The agents' client for Cloudflare Workers AI (its OpenAI-compatible API).

It includes workarounds for Granite micro tool calls on Workers AI, found in 3.1.2 (X3): the
tool arguments arrive JSON-encoded twice, and a request is rejected when an assistant message
with tool calls has no "content". The connector does not handle this by itself.
"""

import json

from agent_framework import BaseChatClient
from agent_framework.openai import OpenAIChatCompletionClient
from openai import AsyncOpenAI

from eai.agents.clients.base import AGENT_CLIENTS, AgentClientProvider
from eai.agents.common import AgentError
from eai.llm.providers.cloudflare import API_BASE, MAX_TOKENS
from eai.settings import AppConfig, DeploymentSettings


def _decode_arguments(arguments):
    """Removes every layer of JSON encoding; anything that is not JSON is returned as is."""
    while isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            break
    return arguments


def _encode_once(arguments):
    """The arguments as a JSON object encoded exactly once."""
    decoded = _decode_arguments(arguments)
    return arguments if isinstance(decoded, str) else json.dumps(decoded)


def _add_missing_content(message, prepared: list[dict]) -> list[dict]:
    """Agent Framework message_preparer hook."""
    for item in prepared:
        if item.get("role") == "assistant" and "tool_calls" in item:
            item.setdefault("content", "")
    return prepared


def _fix_tool_arguments(message, contents: list) -> list:
    """Agent Framework response_parser hook."""
    for content in contents:
        if content.type == "function_call":
            content.arguments = _encode_once(content.arguments)
    return contents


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
            message_preparer=_add_missing_content,
            response_parser=_fix_tool_arguments,
        )

    def output_limit(self, config: AppConfig) -> int | None:
        return MAX_TOKENS
