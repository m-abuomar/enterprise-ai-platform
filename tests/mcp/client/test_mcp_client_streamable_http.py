"""The consumer over streamable HTTP to a server that is already running (2.3.4): error mapping.

No Chroma, no models and no server process: the failures are made up or come from a closed port.
"""

import asyncio
import builtins
import socket
import struct
import threading

import httpx2
import pytest

from eai.mcp.client.consumer import (
    ConsumerTimeout,
    ServerUnreachable,
    ToolFailed,
    exception_leaves,
)
from eai.mcp.client.transport.base import get_connection
from eai.mcp.client.transport.connections.streamable_http import HttpConnection
from tests.mcp.support.mcp_test_helpers import free_port

# The bare name needs ruff's target version 3.11 (see tests/mcp/support/mcp_test_helpers.py).
ExceptionGroup = builtins.ExceptionGroup

URL = "http://h.example:1/mcp"


def translate_failure(exc, url, start_timeout, started):
    """The mapping as one call: a connection to `url`, then translate."""
    return HttpConnection(url).translate_failure(exc, start_timeout, started)


def test_a_closed_port_is_reported_as_unreachable_with_the_url_and_exit_code_3():
    url = f"http://127.0.0.1:{free_port()}/mcp"

    with pytest.raises(ServerUnreachable) as info:
        asyncio.run(asyncio.wait_for(HttpConnection(url).ask("anything"), 60))

    assert info.value.exit_code == 3
    assert url in str(info.value)


@pytest.mark.parametrize(
    ("started", "expected"),
    [
        (False, "could not connect to http://h.example:1/mcp (ConnectError: refused)"),
        (True, "lost the connection to http://h.example:1/mcp (ConnectError: refused)"),
    ],
)
def test_a_connect_error_in_nested_groups_becomes_server_unreachable(started, expected):
    group = ExceptionGroup("outer", [ExceptionGroup("inner", [httpx2.ConnectError("refused")])])

    failure = translate_failure(group, URL, 150.0, started)

    assert isinstance(failure, ServerUnreachable)
    assert str(failure) == expected
    assert failure.exit_code == 3


@pytest.mark.parametrize("started", [False, True])
@pytest.mark.parametrize(
    ("error_class", "name"),
    [
        (httpx2.ReadError, "ReadError"),
        (httpx2.WriteError, "WriteError"),
        (httpx2.CloseError, "CloseError"),
    ],
)
def test_a_dropped_connection_is_unreachable_in_both_phases(error_class, name, started):
    group = ExceptionGroup("outer", [ExceptionGroup("inner", [error_class("dropped")])])

    failure = translate_failure(group, URL, 150.0, started)

    assert isinstance(failure, ServerUnreachable)
    assert str(failure) == f"lost the connection to http://h.example:1/mcp ({name}: dropped)"
    assert failure.exit_code == 3


@pytest.mark.parametrize(
    "error",
    [httpx2.RemoteProtocolError("bad"), httpx2.ReadTimeout("slow")],
)
def test_protocol_errors_and_httpx_timeouts_are_not_recognised(error):
    assert translate_failure(error, URL, 30.0, started=True) is None


def test_a_server_that_accepts_and_resets_the_connection_is_reported_as_unreachable():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    listener.settimeout(0.2)
    url = f"http://127.0.0.1:{listener.getsockname()[1]}/mcp"
    stop = threading.Event()

    def reset_every_connection():
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            # SO_LINGER with a zero timeout makes close() send a reset instead of a clean end.
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            conn.close()

    thread = threading.Thread(target=reset_every_connection, daemon=True)
    thread.start()
    try:
        with pytest.raises(ServerUnreachable) as info:
            asyncio.run(asyncio.wait_for(HttpConnection(url).ask("anything"), 60))
    finally:
        stop.set()
        thread.join(timeout=5)
        listener.close()

    assert info.value.exit_code == 3
    assert url in str(info.value)


def test_a_timeout_before_the_session_is_up_becomes_a_consumer_timeout():
    failure = translate_failure(TimeoutError(), URL, 30.0, started=False)

    assert isinstance(failure, ConsumerTimeout)
    assert str(failure) == "no answer from http://h.example:1/mcp within 30 s"
    assert failure.exit_code == 4


def test_a_timeout_after_the_session_is_up_is_not_recognised():
    assert translate_failure(TimeoutError(), URL, 30.0, started=True) is None


def test_a_consumer_error_inside_a_group_is_passed_through_unchanged():
    error = ToolFailed("unknown doc_type 'nope'")

    assert translate_failure(ExceptionGroup("g", [error]), URL, 30.0, started=True) is error


def test_an_unrelated_exception_is_not_recognised():
    assert translate_failure(ValueError("boom"), URL, 30.0, started=False) is None


def test_exception_leaves_flattens_nested_groups_in_order():
    first, second, third = KeyError("a"), ValueError("b"), TypeError("c")
    group = ExceptionGroup("outer", [ExceptionGroup("inner", [first, second]), third])

    assert list(exception_leaves(group)) == [first, second, third]
    assert list(exception_leaves(first)) == [first]


def test_the_http_connection_is_registered_under_the_name_http():
    assert type(get_connection("http", url=URL)) is HttpConnection


def test_the_url_setting_reaches_the_http_connection():
    assert get_connection("http", url=URL).url == URL
