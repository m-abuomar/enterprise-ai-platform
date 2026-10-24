"""Importing this package registers every loader plugin via @register_loader.

Adding a new format = new file in this directory + one import line here —
the same pattern used by eai/chunking/strategies/__init__.py and
eai/embeddings/providers/__init__.py. Never edit loaders/base.py itself
to add a format.
"""

from eai.loaders.formats import docx, markdown, pdf, text  # noqa: F401

__all__ = ["text", "pdf", "docx", "markdown"]
