"""
Importing this package registers every vector DB adapter with
eai.vector_db.base's registry (via each module's @VECTOR_DB_ADAPTERS.register
decorator, triggered on import).

Adding a new vector DB adapter:
  1. Create src/eai/vector_db/adapters/<new_db>.py, subclassing
     VectorDBAdapter and decorating with @VECTOR_DB_ADAPTERS.register("<name>")
  2. Add one import line below
No existing adapter file or src/eai/vector_db/base.py needs to change.
"""

from . import chroma, pgvector, qdrant  # noqa: F401 — registration side effect

__all__ = ["chroma", "pgvector", "qdrant"]
