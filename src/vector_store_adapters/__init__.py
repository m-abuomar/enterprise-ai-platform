"""
Importing this package registers every vector DB adapter with
src.vector_db_adapters's registry (via each module's @register_adapter
decorator, triggered on import).

Adding a new vector DB adapter:
  1. Create src/vector_store_adapters/<new_db>.py, subclassing
     VectorDBAdapter and decorating with @register_adapter("<name>")
  2. Add one import line below
No existing adapter file or src/vector_db_adapters.py needs to change.
"""

from . import chroma, pgvector, qdrant  # noqa: F401 — registration side effect

__all__ = ["chroma", "pgvector", "qdrant"]
