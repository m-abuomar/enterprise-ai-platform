"""
Importing this package registers every chunking strategy with
eai.chunking.base's registry (via each module's @CHUNKING_STRATEGIES.register
decorator, triggered on import).

Adding a new strategy:
  1. Create src/eai/chunking/strategies/<new_strategy>.py, subclassing
     ChunkingStrategy and decorating with @CHUNKING_STRATEGIES.register("<name>")
  2. Add one import line below
No existing strategy file or src/eai/chunking/base.py needs to change.
"""

from . import recursive, semantic, token  # noqa: F401 — imported for registration side effect

__all__ = ["recursive", "semantic", "token"]
