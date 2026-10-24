"""Importing this package registers every LLM provider plugin via
@register_llm_provider.

Adding a new provider = new file in this directory + one import line here —
the same pattern used by eai/chunking/strategies/__init__.py and
eai/embeddings/providers/__init__.py. Never edit llm_providers.py itself
to add a provider.
"""

from eai.generation_providers import ollama  # noqa: F401

__all__ = ["ollama"]
