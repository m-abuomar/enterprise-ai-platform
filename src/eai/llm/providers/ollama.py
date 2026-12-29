# eai/llm/providers/ollama.py
import ollama

from eai.llm.base import LLM_PROVIDERS, LLMProvider


@LLM_PROVIDERS.register("ollama")
class OllamaProvider(LLMProvider):
    def __init__(
        self,
        model: str,
        temperature: float = 0.0,
        host: str | None = None,
        keep_alive: int | str = 0,
        timeout: float | None = None,
        max_tokens: int | None = None,  # accepted for parity with cloudflare; ignored
    ):
        self.model = model
        self.temperature = temperature
        self.keep_alive = keep_alive  # 0 unloads the model after every call
        # host=None lets the client fall back to OLLAMA_HOST/default; timeout=None is no limit
        self.client = ollama.Client(host=host, timeout=timeout)

    def generate(self, prompt: str) -> str:
        response = self.client.chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": self.temperature},
            keep_alive=self.keep_alive,
        )
        return response["message"]["content"]
