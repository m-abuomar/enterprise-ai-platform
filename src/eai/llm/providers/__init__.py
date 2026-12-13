"""Importing this package registers every LLM provider plugin via
@LLM_PROVIDERS.register.

Adding a new provider = new file in this directory + one import line here —
the same pattern used by eai/chunking/strategies/__init__.py and
eai/embeddings/providers/__init__.py. Never edit llm/base.py itself
to add a provider.
"""

from eai.llm.providers import cloudflare, ollama  # noqa: F401

__all__ = ["cloudflare", "ollama"]
