"""Tests for the Connection base class and its registry (2.3.7): fakes only, no server.

The registry tests swap in an empty registry, so nothing leaks between tests and the real
plugins (added in later steps) are not needed. Messages, call lists and limits are literals on
purpose, so a change fails loudly.
"""

import asyncio
import builtins
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from eai.mcp.client.consumer import (
    ConsumerTimeout,
    ServerUnreachable,
    ToolFailed,
)
from eai.mcp.client.transport import base
from eai.mcp.client.transport.base import (
    DEFAULT_START_TIMEOUT,
    Connection,
    get_connection,
)
from eai.registry import Registry

# The bare name needs ruff's target version 3.11, so it comes from builtins.
ExceptionGroup = builtins.ExceptionGroup

QUESTION = "Should I create a venv inside the Dev Container?"


def tool_result(structured=None, text="", is_error=False):
    return SimpleNamespace(
        is_error=is_error,
        content=[SimpleNamespace(text=text)],
        structured_content=structured,
    )


ASK_OK = tool_result(
    {
        "answer": "No, it is redundant.",
        "sources": ["dev-environment.md"],
        "contexts": ["first context"],
    }
)


class FakeSession:
    """A copy of the small fake in test_mcp_client_consumer.py, kept separate on purpose."""

    def __init__(self, reply=ASK_OK, list_delay=0.0, error=None):
        self.reply = reply
        self.list_delay = list_delay
        self.error = error
        self.calls = []

    async def list_tools(self):
        self.calls.append(("list_tools",))
        if self.list_delay:
            await asyncio.sleep(self.list_delay)
        return SimpleNamespace(tools=[SimpleNamespace(name="ask")])

    async def call_tool(self, name, arguments, *, read_timeout_seconds=None):
        self.calls.append((name, arguments, read_timeout_seconds))
        if self.error is not None:
            raise self.error
        return self.reply


class FakeConnection(Connection):
    """Opens a FakeSession (or fails to open) and records what map_leaves was given."""

    def __init__(self, session=None, open_error=None, open_delay=0.0, mapped=None):
        self.session = session or FakeSession()
        self.open_error = open_error
        self.open_delay = open_delay
        self.mapped = mapped
        self.map_calls = []

    @asynccontextmanager
    async def open_client(self):
        if self.open_delay:
            await asyncio.sleep(self.open_delay)
        if self.open_error is not None:
            raise self.open_error
        yield self.session

    def map_leaves(self, leaves, start_timeout, started):
        self.map_calls.append((leaves, start_timeout, started))
        return self.mapped


@pytest.fixture
def empty_registry(monkeypatch):
    registry = Registry("connection", duplicates="error", set_name=False)
    monkeypatch.setattr(base, "MCP_CONNECTIONS", registry)
    return registry


def test_the_default_start_timeout_is_150_seconds():
    assert DEFAULT_START_TIMEOUT == 150.0


def test_a_registered_name_is_found_and_the_settings_reach_the_constructor(empty_registry):
    @base.MCP_CONNECTIONS.register("fake")
    class Fake(Connection):
        def __init__(self, url=None):
            self.url = url

    connection = get_connection("fake", url="http://h.example:1/mcp")

    assert type(connection) is Fake
    assert connection.url == "http://h.example:1/mcp"
    assert empty_registry.items() == [("fake", Fake)]


def test_the_decorator_returns_the_class_unchanged(empty_registry):
    class Fake(Connection):
        pass

    assert base.MCP_CONNECTIONS.register("fake")(Fake) is Fake


def test_an_unknown_name_raises_and_lists_the_registered_names(empty_registry):
    base.MCP_CONNECTIONS.register("one")(Connection)
    base.MCP_CONNECTIONS.register("two")(Connection)

    with pytest.raises(ValueError) as info:
        get_connection("nope")

    assert str(info.value) == "Unknown connection 'nope'. Available: ['one', 'two']"


def test_a_duplicate_name_raises_and_keeps_the_first_class(empty_registry):
    class First(Connection):
        pass

    class Second(Connection):
        pass

    base.MCP_CONNECTIONS.register("same")(First)

    with pytest.raises(ValueError) as info:
        base.MCP_CONNECTIONS.register("same")(Second)

    assert str(info.value) == "Connection 'same' already registered"
    assert empty_registry.items() == [("same", First)]


def test_the_base_hooks_are_not_implemented():
    with pytest.raises(NotImplementedError):
        Connection().open_client()
    with pytest.raises(NotImplementedError):
        Connection().map_leaves([], 1.0, False)


def test_a_successful_run_lists_the_tools_then_asks_and_returns_the_result():
    connection = FakeConnection()

    result = asyncio.run(connection.ask(QUESTION, k=2, doc_type="primary"))

    assert result.answer == "No, it is redundant."
    assert result.sources == ["dev-environment.md"]
    assert result.contexts == ["first context"]
    assert connection.session.calls == [
        ("list_tools",),
        ("ask", {"question": QUESTION, "k": 2, "doc_type": "primary"}, 300.0),
    ]
    assert connection.map_calls == []


def test_the_timeouts_reach_the_calls():
    connection = FakeConnection()

    asyncio.run(connection.ask(QUESTION, with_hits=False, ask_timeout=7.0))

    assert connection.session.calls[1] == ("ask", {"question": QUESTION}, 7.0)


def test_a_failure_while_opening_is_mapped_with_started_false():
    opening = OSError("cannot open")
    mapped = ServerUnreachable("mapped message")
    connection = FakeConnection(open_error=opening, mapped=mapped)

    with pytest.raises(ServerUnreachable) as info:
        asyncio.run(connection.ask(QUESTION, start_timeout=30.0))

    assert info.value is mapped
    assert info.value.__cause__ is opening
    assert connection.map_calls == [([opening], 30.0, False)]


def test_a_failure_after_the_client_is_up_is_mapped_with_started_true():
    late = ValueError("late")
    mapped = ServerUnreachable("mapped message")
    connection = FakeConnection(session=FakeSession(error=late), mapped=mapped)

    with pytest.raises(ServerUnreachable) as info:
        asyncio.run(connection.ask(QUESTION, start_timeout=30.0))

    assert info.value is mapped
    assert info.value.__cause__ is late
    assert connection.map_calls == [([late], 30.0, True)]


def test_an_exception_the_mapping_does_not_recognise_is_raised_unchanged():
    late = ValueError("late")
    connection = FakeConnection(session=FakeSession(error=late), mapped=None)

    with pytest.raises(ValueError) as info:
        asyncio.run(connection.ask(QUESTION))

    assert info.value is late
    assert connection.map_calls == [([late], 150.0, True)]


def test_a_consumer_error_from_the_run_passes_through_without_the_mapping():
    failed = tool_result(text="Error executing tool ask: boom", is_error=True)
    connection = FakeConnection(session=FakeSession(reply=failed), mapped=ServerUnreachable("no"))

    with pytest.raises(ToolFailed) as info:
        asyncio.run(connection.ask(QUESTION))

    assert str(info.value) == "Error executing tool ask: boom"
    assert connection.map_calls == []


def test_translate_failure_flattens_groups_in_order_for_the_mapping():
    first, second, third = KeyError("a"), ValueError("b"), TypeError("c")
    group = ExceptionGroup("outer", [ExceptionGroup("inner", [first, second]), third])
    connection = FakeConnection(mapped=None)

    assert connection.translate_failure(group, 150.0, False) is None
    assert connection.map_calls == [([first, second, third], 150.0, False)]


def test_translate_failure_returns_a_consumer_error_inside_groups_as_it_is():
    error = ToolFailed("unknown doc_type 'nope'")
    connection = FakeConnection(mapped=ServerUnreachable("no"))

    group = ExceptionGroup("outer", [ExceptionGroup("inner", [error])])

    assert connection.translate_failure(group, 150.0, True) is error
    assert connection.map_calls == []


def test_the_start_limit_stops_a_client_that_never_opens_and_is_mapped_as_not_started():
    mapped = ConsumerTimeout("mapped timeout")
    connection = FakeConnection(open_delay=30.0, mapped=mapped)

    with pytest.raises(ConsumerTimeout) as info:
        asyncio.run(connection.ask(QUESTION, start_timeout=0.2))

    assert info.value is mapped
    ((leaves, start_timeout, started),) = connection.map_calls
    assert [type(leaf) for leaf in leaves] == [TimeoutError]
    assert (start_timeout, started) == (0.2, False)


def test_the_start_limit_does_not_apply_once_the_client_is_up():
    connection = FakeConnection(session=FakeSession(list_delay=0.6))

    result = asyncio.run(connection.ask(QUESTION, start_timeout=0.2))

    assert result.answer == "No, it is redundant."
    assert connection.map_calls == []


class ResourceSession:
    """Answers the resource calls; a delay or an error can be set for read_resource."""

    def __init__(self, text='["a.md"]', read_delay=0.0, error=None):
        self.text = text
        self.read_delay = read_delay
        self.error = error
        self.calls = []

    async def list_resources(self, *, cursor=None):
        self.calls.append(("list_resources", cursor))
        if self.error is not None:
            raise self.error
        return SimpleNamespace(resources=[SimpleNamespace(uri="eai://sources")], next_cursor=None)

    async def list_resource_templates(self, *, cursor=None):
        self.calls.append(("list_resource_templates", cursor))
        template = SimpleNamespace(uri_template="eai://sources/type/{doc_type}")
        return SimpleNamespace(resource_templates=[template], next_cursor=None)

    async def read_resource(self, uri):
        self.calls.append(("read_resource", uri))
        if self.read_delay:
            await asyncio.sleep(self.read_delay)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(contents=[SimpleNamespace(text=self.text)])


def test_list_resources_returns_the_uris_and_templates_through_the_opened_client():
    connection = FakeConnection(session=ResourceSession())

    result = asyncio.run(connection.list_resources())

    assert result.resources == ["eai://sources"]
    assert result.templates == ["eai://sources/type/{doc_type}"]
    assert connection.session.calls == [
        ("list_resources", None),
        ("list_resource_templates", None),
    ]
    assert connection.map_calls == []


def test_read_resource_returns_the_text_and_sends_the_uri():
    connection = FakeConnection(session=ResourceSession(text="hello"))

    result = asyncio.run(connection.read_resource("eai://sources"))

    assert result == "hello"
    assert connection.session.calls == [("read_resource", "eai://sources")]
    assert connection.map_calls == []


def test_the_resource_timeout_reaches_the_read_and_exits_4():
    connection = FakeConnection(session=ResourceSession(read_delay=1.0))

    with pytest.raises(ConsumerTimeout) as info:
        asyncio.run(connection.read_resource("eai://x", resource_timeout=0.05))

    assert "read_resource did not answer within 0.05 s" in str(info.value)


def test_a_failure_while_opening_for_a_read_is_mapped_with_started_false():
    opening = OSError("no route")
    mapped = ServerUnreachable("the server is down")
    connection = FakeConnection(open_error=opening, mapped=mapped)

    with pytest.raises(ServerUnreachable) as info:
        asyncio.run(connection.read_resource("eai://x", start_timeout=9.0))

    assert info.value is mapped
    assert connection.map_calls == [([opening], 9.0, False)]


def test_a_failure_after_the_client_is_up_for_a_listing_is_mapped_with_started_true():
    broken = OSError("connection lost")
    mapped = ServerUnreachable("the server went away")
    connection = FakeConnection(session=ResourceSession(error=broken), mapped=mapped)

    with pytest.raises(ServerUnreachable) as info:
        asyncio.run(connection.list_resources(start_timeout=9.0))

    assert info.value is mapped
    assert connection.map_calls == [([broken], 9.0, True)]


def test_the_start_limit_does_not_apply_to_a_read_once_the_client_is_up():
    connection = FakeConnection(session=ResourceSession(text="slow", read_delay=0.2))

    result = asyncio.run(connection.read_resource("eai://x", start_timeout=0.05))

    assert result == "slow"


def test_the_built_in_connections_are_registered_and_a_duplicate_is_rejected():
    import eai.mcp.client.transport.connections  # noqa: F401 — registers stdio and http

    assert {"stdio", "http"} <= set(base.MCP_CONNECTIONS.names())
    with pytest.raises(ValueError) as info:
        base.MCP_CONNECTIONS.register("stdio")(Connection)

    assert str(info.value) == "Connection 'stdio' already registered"
