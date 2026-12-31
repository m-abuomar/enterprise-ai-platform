"""TOOL_LIMITS and the server's tools must name the same things (Story 2.6.7).

A tool without an entry would quietly get DEFAULT_LIMITS and no --<tool>-* flags. Only the
registration is used here: no Chroma, no models, no set-up.
"""

import asyncio

from eai.mcp.server import app as app_module


def test_every_tool_has_an_entry_in_tool_limits_and_no_entry_is_left_over():
    server = app_module.create_server(context=None)

    tools = asyncio.run(server.list_tools())

    assert sorted(tool.name for tool in tools) == sorted(app_module.TOOL_LIMITS)
