# eai/generation_providers/ollama.py
import ollama

from eai.llm_providers import LLMProvider, register_llm_provider


@register_llm_provider("ollama")
class OllamaProvider(LLMProvider):
    def __init__(
        self,
        model: str,
        temperature: float = 0.0,
        host: str | None = None,
        keep_alive: int | str = 0,
    ):
        self.model = model
        self.temperature = temperature
        self.keep_alive = keep_alive  # 0 unloads the model after every call
        self.client = ollama.Client(
            host=host
        )  # host=None lets the client fall back to OLLAMA_HOST/default

    def generate(self, prompt: str) -> str:
        response = self.client.chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": self.temperature},
            keep_alive=self.keep_alive,
        )
        return response["message"]["content"]
