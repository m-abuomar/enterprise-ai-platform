"""decode_json_or_event_stream: the two reply forms of the streamable HTTP endpoint (2.4.4).

A call that arrives while the server set-up is still running was observed to come back as an
event stream (a ": ping" comment, then "event: message" and "data: ..."), a later call as plain
JSON. The framing below follows that observation; the JSON inside is shortened.
"""

import json

import pytest

from tests.mcp.support.response_decoding import decode_json_or_event_stream

MESSAGE = {"jsonrpc": "2.0", "id": 2, "result": {"ok": True}}
PLAIN = json.dumps(MESSAGE).encode()
PING_THEN_MESSAGE = b": ping\r\n\r\nevent: message\r\ndata: " + PLAIN + b"\r\n\r\n"


def test_plain_json_is_decoded():
    assert decode_json_or_event_stream(PLAIN) == MESSAGE


def test_plain_json_with_leading_whitespace_is_decoded():
    assert decode_json_or_event_stream(b"\n  " + PLAIN) == MESSAGE


def test_an_event_stream_with_a_ping_in_front_is_decoded():
    assert decode_json_or_event_stream(PING_THEN_MESSAGE) == MESSAGE


def test_a_str_is_accepted_as_well_as_bytes():
    assert decode_json_or_event_stream(PING_THEN_MESSAGE.decode()) == MESSAGE


def test_the_last_data_event_wins():
    other = {"jsonrpc": "2.0", "id": 3, "result": {}}
    second = b"event: message\r\ndata: " + json.dumps(other).encode() + b"\r\n\r\n"

    assert decode_json_or_event_stream(PING_THEN_MESSAGE + second) == other


@pytest.mark.parametrize("raw", [b"", b": ping\r\n\r\n", b"not json at all"])
def test_anything_else_is_rejected_with_a_clear_error(raw):
    with pytest.raises(ValueError, match="neither JSON nor an event stream"):
        decode_json_or_event_stream(raw)
