"""Decoding of a response from the MCP HTTP endpoint: plain JSON or an event stream."""

import json


def decode_json_or_event_stream(raw):
    """Decode a streamable-HTTP reply that is plain JSON or an event stream (Story 2.4.4).

    A call that arrives while the server set-up is still running was observed to come back as
    an event stream (a ": ping" comment, then "event: message" and "data: <json>"), a later
    call as plain JSON. Returns the JSON-RPC message; with several data lines, the last one.
    """
    text = raw.decode() if isinstance(raw, bytes) else raw
    stripped = text.lstrip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    data = [
        line.removeprefix("data:").strip() for line in text.splitlines() if line.startswith("data:")
    ]
    if not data:
        raise ValueError(f"neither JSON nor an event stream: {text[:200]!r}")
    return json.loads(data[-1])
