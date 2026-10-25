# eai/llm/base.py
from __future__ import annotations

from abc import ABC, abstractmethod

from eai.settings import AppConfig


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str: ...


_REGISTRY: dict[str, type[LLMProvider]] = {}


def register_llm_provider(name: str):
    def decorator(cls):
        _REGISTRY[name] = cls
        return cls

    return decorator


def get_llm_provider(name: str, **kwargs) -> LLMProvider:
    if name not in _REGISTRY:
        raise ValueError(f"Unknown LLM provider '{name}'. Available: {list(_REGISTRY)}")
    return _REGISTRY[name](**kwargs)


def get_llm_provider_from_config(config: AppConfig) -> LLMProvider:
    return get_llm_provider(
        config.llm.provider,
        model=config.llm.model_name,
        temperature=config.llm.temperature,
        keep_alive=config.llm.keep_alive,
    )


def _build_grounded_prompt(question: str, documents: list[str], metadatas: list[dict]) -> str:
    context = "\n\n".join(
        f"[Source: {meta['source']}]\n{doc}" for doc, meta in zip(documents, metadatas)
    )
    return f"""You are answering questions using only the provided context.
Cite the source filename for any claim you make. If the context doesn't
contain the answer, say so — do not guess.

Context:
{context}

Question: {question}
Answer:"""


def answer_from_context(
    llm_provider: LLMProvider,
    question: str,
    documents: list[str],
    metadatas: list[dict],
) -> str:
    """Build the grounded prompt from the retrieved chunks and return the provider's answer."""
    return llm_provider.generate(_build_grounded_prompt(question, documents, metadatas))
