"""MCP server for the RAG app (Story 2.2).

This module only holds the identity constants. It must stay free of heavy imports:
building the embedder, adapter and LLM happens in context.build_context(), never at import.

The version describes the server's interface (tool names, resource URIs, result shapes),
not the story number. While it is 0.x: bump the minor version when the surface changes
(a tool or resource added, removed or reshaped) and the patch version for fixes that leave
the surface alone.
"""

SERVER_NAME = "eai"
__version__ = "1.0.0"
