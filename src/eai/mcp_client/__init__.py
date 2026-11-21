"""A small MCP client for the RAG server's tools (Story 2.3.3).

Kept free of heavy imports: the server builds the embedder, adapter and model, this side
only talks to it through the SDK.
"""
