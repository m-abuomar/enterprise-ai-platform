# eai/llm/base.py
from __future__ import annotations

import re
from abc import ABC, abstractmethod

from eai.registry import Registry
from eai.settings import AppConfig, PromptConfig


class LLMProvider(ABC):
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
    return get_llm_provider(
        config.llm.provider,
        model=config.llm.model_name,
        temperature=config.llm.temperature,
        keep_alive=config.llm.keep_alive,
        timeout=config.llm.timeout,
        max_tokens=config.llm.max_tokens,
    )


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _render(template: str, values: dict[str, str]) -> str:
    """Fill {name} placeholders in one pass over the template. Inserted text is never scanned
    again, so a chunk containing "{question}" stays as written, and braces that are not
    placeholders (JSON in the instructions, say) are left alone."""
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def format_context(passages: list[tuple[str, str]], prompt: PromptConfig) -> str:
    """Formats (source, text) pairs with config.llm.prompt and joins them."""
    return prompt.context_separator.join(
        _render(prompt.source_format, {"source": source, "text": text}) for source, text in passages
    )


def build_grounded_prompt(
    question: str,
    documents: list[str],
    metadatas: list[dict],
    prompt: PromptConfig | None = None,
) -> str:
    if prompt is None:
        prompt = PromptConfig()
    context = format_context(
        [(meta["source"], doc) for doc, meta in zip(documents, metadatas)], prompt
    )
    return _render(prompt.template, {"context": context, "question": question})
