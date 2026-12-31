"""Unit tests for resource reading in the MCP consumer (Story 2.4.3): a fake session only.

The timeout default, exit codes and error wording are literals on purpose, so a change in the
consumer fails loudly.
"""

import asyncio
from types import SimpleNamespace

import pytest
from mcp import MCPError

from eai.mcp.client.consumer import (
    DEFAULT_RESOURCE_TIMEOUT,
    ConsumerError,
    ConsumerTimeout,
    ToolFailed,
    UnexpectedResult,
    list_resources,
    read_resource,
)

HANG = object()  # a reply that never arrives


class Uri:
    """Stands in for a URL object the SDK may put in Resource.uri."""

    def __init__(self, text):
        self.text = text

    def __str__(self):
        return self.text


def resource(uri):
    return SimpleNamespace(uri=uri)


def template(uri_template):
    return SimpleNamespace(uri_template=uri_template)


def resource_page(items, next_cursor=None):
    return SimpleNamespace(resources=items, next_cursor=next_cursor)


def template_page(items, next_cursor=None):
    return SimpleNamespace(resource_templates=items, next_cursor=next_cursor)


def text_result(*texts):
    return SimpleNamespace(contents=[SimpleNamespace(text=text) for text in texts])


class FakeSession:
    """List replies are keyed by cursor, read replies by URI.

    An Exception is raised, HANG never answers.
    """

    def __init__(self, resources=None, templates=None, reads=None):
        self.resources = resources if resources is not None else {None: resource_page([])}
        self.templates = templates if templates is not None else {None: template_page([])}
        self.reads = reads or {}
        self.calls = []

    async def _reply(self, reply):
        if reply is HANG:
            await asyncio.sleep(30)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def list_resources(self, *, cursor=None):
        self.calls.append(("list_resources", cursor))
        return await self._reply(self.resources[cursor])

    async def list_resource_templates(self, *, cursor=None):
        self.calls.append(("list_resource_templates", cursor))
        return await self._reply(self.templates[cursor])

    async def read_resource(self, uri):
        self.calls.append(("read_resource", uri))
        return await self._reply(self.reads[uri])


def listing(session, **kwargs):
    return asyncio.run(list_resources(session, **kwargs))


def read(session, uri, **kwargs):
    return asyncio.run(read_resource(session, uri, **kwargs))


def test_the_default_resource_timeout_is_60_seconds():
    assert DEFAULT_RESOURCE_TIMEOUT == 60.0


def test_the_listing_has_the_resource_uris_and_the_template_uris_in_order():
    session = FakeSession(
        resources={None: resource_page([resource("eai://sources"), resource("eai://chunks")])},
        templates={None: template_page([template("eai://sources/type/{doc_type}")])},
    )
    result = listing(session)
    assert result.resources == ["eai://sources", "eai://chunks"]
    assert result.templates == ["eai://sources/type/{doc_type}"]


def test_an_empty_listing_is_empty_lists():
    result = listing(FakeSession())
    assert result.resources == []
    assert result.templates == []


def test_a_uri_object_is_turned_into_text():
    session = FakeSession(resources={None: resource_page([resource(Uri("eai://sources"))])})
    assert listing(session).resources == ["eai://sources"]


def test_next_cursor_is_followed_until_the_server_sends_none():
    session = FakeSession(
        resources={
            None: resource_page([resource("eai://a")], next_cursor="c2"),
            "c2": resource_page([resource("eai://b")]),
        }
    )
    result = listing(session)
    assert result.resources == ["eai://a", "eai://b"]
    assert session.calls == [
        ("list_resources", None),
        ("list_resources", "c2"),
        ("list_resource_templates", None),
    ]


def test_template_pages_are_followed_too():
    session = FakeSession(
        templates={
            None: template_page([template("eai://x/{a}")], next_cursor="t2"),
            "t2": template_page([template("eai://y/{b}")]),
        }
    )
    assert listing(session).templates == ["eai://x/{a}", "eai://y/{b}"]


def test_a_repeated_cursor_exits_4_instead_of_looping():
    session = FakeSession(
        resources={
            None: resource_page([], next_cursor="c1"),
            "c1": resource_page([], next_cursor="c1"),
        }
    )
    with pytest.raises(UnexpectedResult) as info:
        listing(session)
    assert info.value.exit_code == 4
    assert "list_resources repeated the cursor 'c1'" in str(info.value)


def test_a_protocol_error_while_listing_exits_4_and_names_the_call():
    session = FakeSession(resources={None: MCPError(-32603, "internal")})
    with pytest.raises(ConsumerError) as info:
        listing(session)
    assert type(info.value) is ConsumerError
    assert info.value.exit_code == 4
    assert "list_resources: protocol error -32603" in str(info.value)


def test_a_listing_that_does_not_answer_exits_4_and_names_the_limit():
    session = FakeSession(resources={None: HANG})
    with pytest.raises(ConsumerTimeout) as info:
        listing(session, timeout=0.05)
    assert info.value.exit_code == 4
    assert "list_resources did not answer within 0.05 s" in str(info.value)


def test_a_read_returns_the_text_and_sends_the_uri():
    session = FakeSession(reads={"eai://sources": text_result('["a.md"]')})
    assert read(session, "eai://sources") == '["a.md"]'
    assert session.calls == [("read_resource", "eai://sources")]


def test_several_text_items_are_joined_in_order():
    session = FakeSession(reads={"eai://x": text_result("one", "two")})
    assert read(session, "eai://x") == "onetwo"


def test_an_unknown_uri_exits_1():
    error = MCPError(-32602, "Unknown resource: eai://nope")
    session = FakeSession(reads={"eai://nope": error})
    with pytest.raises(ToolFailed) as info:
        read(session, "eai://nope")
    assert info.value.exit_code == 1


def test_the_unknown_uri_message_reaches_the_error_text():
    # Assumes str(MCPError) carries the server's message; a failure here says it does not.
    error = MCPError(-32602, "Unknown resource: eai://nope")
    session = FakeSession(reads={"eai://nope": error})
    with pytest.raises(ToolFailed) as info:
        read(session, "eai://nope")
    assert "Unknown resource: eai://nope" in str(info.value)


def test_any_other_protocol_error_while_reading_exits_4():
    session = FakeSession(reads={"eai://x": MCPError(-32603, "internal")})
    with pytest.raises(ConsumerError) as info:
        read(session, "eai://x")
    assert type(info.value) is ConsumerError
    assert info.value.exit_code == 4
    assert "read_resource: protocol error -32603" in str(info.value)


def test_binary_content_exits_4():
    binary = SimpleNamespace(contents=[SimpleNamespace(blob="AAAA")])
    session = FakeSession(reads={"eai://x": binary})
    with pytest.raises(UnexpectedResult) as info:
        read(session, "eai://x")
    assert info.value.exit_code == 4
    assert "not text for eai://x" in str(info.value)


def test_no_contents_exits_4():
    session = FakeSession(reads={"eai://x": SimpleNamespace(contents=[])})
    with pytest.raises(UnexpectedResult) as info:
        read(session, "eai://x")
    assert info.value.exit_code == 4
    assert "no contents for eai://x" in str(info.value)


def test_a_read_that_does_not_answer_exits_4_and_names_the_limit():
    session = FakeSession(reads={"eai://x": HANG})
    with pytest.raises(ConsumerTimeout) as info:
        read(session, "eai://x", timeout=0.05)
    assert info.value.exit_code == 4
    assert "read_resource did not answer within 0.05 s" in str(info.value)
