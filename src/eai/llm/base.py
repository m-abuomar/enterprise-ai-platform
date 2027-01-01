# eai/llm/base.py
from __future__ import annotations

from abc import ABC, abstractmethod

from eai.llm.prompt import build_grounded_prompt
from eai.registry import Registry
from eai.settings import AppConfig, PromptConfig


class LLMProvider(ABC):
    @classmethod
    def from_config(cls, config: AppConfig) -> LLMProvider:
        """Build the provider from config.yml's llm section."""
        return cls(
            model=config.llm.model_name,
            temperature=config.llm.temperature,
            keep_alive=config.llm.keep_alive,
            timeout=config.llm.timeout,
            max_tokens=config.llm.max_tokens,
        )

    @abstractmethod
    def generate(self, prompt: str) -> str: ...

    def answer_from_context(
        self,
        question: str,
        documents: list[str],
        metadatas: list[dict],
        prompt: PromptConfig | None = None,
    ) -> str:
        """Build the grounded prompt from the retrieved chunks and return this provider's answer.

        `prompt` carries the settings from config.llm.prompt; None means the defaults.
        """
        return self.generate(build_grounded_prompt(question, documents, metadatas, prompt))


# Filled on the first lookup, which imports the plugin modules (see eai.registry). Each one
# is decorated with @LLM_PROVIDERS.register("<name>"). A duplicate name raises ValueError.
LLM_PROVIDERS: Registry[type[LLMProvider]] = Registry(
    "LLM provider", set_name=False, plugins="eai.llm.providers"
)


def get_llm_provider(name: str, **kwargs) -> LLMProvider:
    return LLM_PROVIDERS.create(name, **kwargs)


def get_llm_provider_from_config(config: AppConfig) -> LLMProvider:
    return LLM_PROVIDERS.require(config.llm.provider).from_config(config)
