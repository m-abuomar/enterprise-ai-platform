"""The consumer over streamable HTTP to a server that is already running (2.3.4): error mapping.

No Chroma, no models and no server process: the failures are made up or come from a closed port.
"""

import asyncio
import builtins

import httpx2
import pytest

from eai.mcp_client.consumer import (
    ConsumerTimeout,
    ServerUnreachable,
    ToolFailed,
    exception_leaves,
)
from eai.mcp_client.streamable_http import ask_through_streamable_http, translate_failure
from tests.mcp_test_helpers import free_port

# The bare name needs ruff's target version 3.11 (see tests/mcp_test_helpers.py).
ExceptionGroup = builtins.ExceptionGroup

URL = "http://h.example:1/mcp"


def test_a_closed_port_is_reported_as_unreachable_with_the_url_and_exit_code_3():
    url = f"http://127.0.0.1:{free_port()}/mcp"

    with pytest.raises(ServerUnreachable) as info:
        asyncio.run(asyncio.wait_for(ask_through_streamable_http("anything", url), 60))

    assert info.value.exit_code == 3
    assert url in str(info.value)


@pytest.mark.parametrize(
    ("started", "expected"),
    [
        (False, "could not connect to http://h.example:1/mcp (refused)"),
        (True, "lost the connection to http://h.example:1/mcp (refused)"),
    ],
)
def test_a_connect_error_in_nested_groups_becomes_server_unreachable(started, expected):
    group = ExceptionGroup("outer", [ExceptionGroup("inner", [httpx2.ConnectError("refused")])])

    failure = translate_failure(group, URL, 150.0, started)

    assert isinstance(failure, ServerUnreachable)
    assert str(failure) == expected
    assert failure.exit_code == 3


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
