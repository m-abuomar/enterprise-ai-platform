"""Importing this package registers every loader plugin via @register_loader.

Adding a new format = new file in this directory + one import line here —
the same pattern used by eai/chunking_strategies/__init__.py and
eai/embedding_providers/__init__.py. Never edit document_loader.py itself
to add a format.
"""

from eai.loaders import docx, markdown, pdf, text  # noqa: F401

__all__ = ["text", "pdf", "docx", "markdown"]
