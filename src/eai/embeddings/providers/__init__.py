"""
Importing this package registers every embedding provider with
eai.embeddings.base's registry (via each module's @register_provider
decorator, triggered on import).

Adding a new provider:
  1. Create src/eai/embeddings/providers/<new_provider>.py, subclassing
     EmbeddingProvider and decorating with @register_provider("<name>")
  2. Add one import line below
No existing provider file or src/eai/embeddings/base.py needs to change.
"""

from . import ollama, sentence_transformers  # noqa: F401 — registration side effect

__all__ = ["ollama", "sentence_transformers"]
