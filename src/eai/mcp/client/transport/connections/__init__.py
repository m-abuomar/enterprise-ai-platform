"""
Importing this package registers every client connection with
eai.mcp.client.transport.base's registry (via each module's @register_connection
decorator, triggered on import).

Adding a new connection:
  1. Create src/eai/mcp/client/transport/connections/<new_connection>.py, subclassing
     Connection and decorating with @register_connection("<name>")
  2. Add one import line below
No existing connection file or src/eai/mcp/client/transport/base.py needs to change.
"""

from . import stdio, streamable_http  # noqa: F401 — imported for registration side effect

__all__ = ["stdio", "streamable_http"]
