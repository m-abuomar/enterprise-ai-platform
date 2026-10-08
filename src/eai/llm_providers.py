# eai/llm_providers.py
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
