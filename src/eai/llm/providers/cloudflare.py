# eai/llm/providers/cloudflare.py
"""Cloudflare Workers AI provider (Story 1.8.4), over the REST API with the standard library.

Credentials come from the constructor or, if absent, from CLOUDFLARE_ACCOUNT_ID and
CLOUDFLARE_API_TOKEN (environment or .env, via DeploymentSettings). The token is never
put into an error message.
"""

import json
import urllib.error
import urllib.request

from eai.llm.base import LLM_PROVIDERS, LLMProvider
from eai.settings import DEFAULT_MAX_TOKENS, DEFAULT_MODEL_TIMEOUT, DeploymentSettings

API_BASE = "https://api.cloudflare.com/client/v4"


class CloudflareError(RuntimeError):
    """A Workers AI request failed. The message never includes credentials."""


def _error_messages(body: bytes) -> str:
    try:
        errors = json.loads(body).get("errors") or []
        return "; ".join(str(e.get("message", e)) for e in errors)
    except (ValueError, AttributeError):
        return ""


@LLM_PROVIDERS.register("cloudflare")
class CloudflareProvider(LLMProvider):
    def __init__(
        self,
        model: str,
        temperature: float = 0.0,
        keep_alive: int | str = 0,  # accepted for interface parity with ollama; ignored
        account_id: str | None = None,
        api_token: str | None = None,
        timeout: float = DEFAULT_MODEL_TIMEOUT,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ):
        if not account_id or not api_token:
            settings = DeploymentSettings()
            account_id = account_id or settings.cloudflare_account_id
            api_token = api_token or settings.cloudflare_api_token
        if not account_id or not api_token:
            raise ValueError(
                "The cloudflare provider needs CLOUDFLARE_ACCOUNT_ID and "
                "CLOUDFLARE_API_TOKEN (set both in the environment or .env)."
            )
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.max_tokens = max_tokens
        self._account_id = account_id
        self._api_token = api_token

    def generate(self, prompt: str) -> str:
        url = f"{API_BASE}/accounts/{self._account_id}/ai/run/{self.model}"
        body = {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            detail = _error_messages(exc.read())
            if exc.code == 429:
                raise CloudflareError(
                    "Workers AI returned HTTP 429: the daily free allocation (10,000 "
                    "Neurons) is probably used up, or the request rate is too high. " + detail
                ) from None
            raise CloudflareError(f"Workers AI returned HTTP {exc.code}: {detail}") from None
        except urllib.error.URLError as exc:
            raise CloudflareError(f"could not reach Workers AI: {exc.reason}") from None

        if not payload.get("success", True):
            detail = "; ".join(str(e.get("message", e)) for e in payload.get("errors") or [])
            raise CloudflareError(f"Workers AI reported failure: {detail}")

        result = payload.get("result") or {}
        try:
            choice = result["choices"][0]
            if choice.get("finish_reason") == "length":
                raise CloudflareError(
                    "the answer was cut off at the output limit of "
                    f"{self.max_tokens} tokens (llm.max_tokens)"
                )
            return choice["message"]["content"]
        except (KeyError, IndexError, TypeError, AttributeError):
            if isinstance(result.get("response"), str):
                return result["response"]
        raise CloudflareError("unexpected response shape from Workers AI (no message content)")
