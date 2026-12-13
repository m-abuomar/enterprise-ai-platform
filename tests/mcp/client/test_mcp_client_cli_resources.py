"""Tests for the resource options of the MCP consumer's command line (Story 2.4.3).

A fake connection, no server. Option names, exit codes and the printed layout are literals on
purpose, so a change fails loudly.
"""

import subprocess
import sys

import pytest

from eai.mcp.client.__main__ import main
from eai.mcp.client.consumer import (
    ConsumerTimeout,
    ResourceListing,
    ServerStartFailed,
    ToolFailed,
)
from tests.support.paths import SRC

LISTING = ResourceListing(
    resources=["eai://sources", "eai://chunks"],
    templates=["eai://sources/type/{doc_type}"],
)
TEXT = '["a.md", "b.md"]'


def fake_getter(listing=LISTING, text=TEXT, error=None):
    """A stand-in for get_connection: records the names asked for and every call made."""
    requests = []
    calls = []

    class FakeConnection:
        async def list_resources(self, **options):
            calls.append(("list_resources", options))
            if error is not None:
                raise error
            return listing

        async def read_resource(self, uri, **options):
            calls.append(("read_resource", uri, options))
            if error is not None:
                raise error
            return text

        async def ask(self, question, **options):
            calls.append(("ask", question, options))
            raise AssertionError("ask must not be called in a resource mode")

    def getter(name, **settings):
        requests.append((name, settings))
        return FakeConnection()

    getter.requests = requests
    getter.calls = calls
    return getter


def test_list_resources_prints_both_blocks_and_returns_0(capsys):
    getter = fake_getter()
    assert main(["--list-resources"], connection_getter=getter) == 0
    assert capsys.readouterr().out == (
        "Resources:\n"
        "- eai://sources\n"
        "- eai://chunks\n"
        "Resource templates:\n"
        "- eai://sources/type/{doc_type}\n"
    )
    assert getter.requests == [("stdio", {})]


def test_an_empty_listing_says_none_for_each_block(capsys):
    getter = fake_getter(listing=ResourceListing(resources=[], templates=[]))
    assert main(["--list-resources"], connection_getter=getter) == 0
    assert capsys.readouterr().out == "Resources: (none)\nResource templates: (none)\n"


def test_list_resources_sends_the_default_timeouts(capsys):
    getter = fake_getter()
    main(["--list-resources"], connection_getter=getter)
    assert getter.calls == [("list_resources", {"start_timeout": 150.0, "resource_timeout": 60.0})]


def test_read_resource_prints_the_server_text_and_returns_0(capsys):
    getter = fake_getter()
    assert main(["--read-resource", "eai://sources"], connection_getter=getter) == 0
    assert capsys.readouterr().out == '["a.md", "b.md"]\n'
    assert getter.requests == [("stdio", {})]


def test_read_resource_sends_the_uri_and_the_default_timeouts(capsys):
    getter = fake_getter()
    main(["--read-resource", "eai://sources"], connection_getter=getter)
    assert getter.calls == [
        (
            "read_resource",
            "eai://sources",
            {"start_timeout": 150.0, "resource_timeout": 60.0},
        )
    ]


def test_a_text_that_ends_with_a_newline_gets_no_second_one(capsys):
    getter = fake_getter(text="one line\n")
    main(["--read-resource", "eai://x"], connection_getter=getter)
    assert capsys.readouterr().out == "one line\n"


def test_the_timeout_options_reach_the_connection(capsys):
    getter = fake_getter()
    argv = ["--read-resource", "eai://x", "--start-timeout", "7", "--resource-timeout", "9"]
    main(argv, connection_getter=getter)
    assert getter.calls[0][2] == {"start_timeout": 7.0, "resource_timeout": 9.0}


def test_url_asks_for_the_http_connection_in_a_resource_mode(capsys):
    getter = fake_getter()
    argv = ["--list-resources", "--url", "http://h.example:1/mcp"]
    main(argv, connection_getter=getter)
    assert getter.requests == [("http", {"url": "http://h.example:1/mcp"})]


def test_a_rejected_uri_returns_1_and_prints_the_server_message_to_stderr(capsys):
    getter = fake_getter(error=ToolFailed("Unknown resource: eai://nope"))
    assert main(["--read-resource", "eai://nope"], connection_getter=getter) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Error: Unknown resource: eai://nope\n"


def test_a_server_that_failed_to_start_returns_3(capsys):
    getter = fake_getter(error=ServerStartFailed("the server exited"))
    assert main(["--list-resources"], connection_getter=getter) == 3
    assert capsys.readouterr().err == "Error: the server exited\n"


def test_a_timeout_returns_4(capsys):
    getter = fake_getter(error=ConsumerTimeout("read_resource did not answer within 60 s"))
    assert main(["--read-resource", "eai://chunks"], connection_getter=getter) == 4
    assert "did not answer within 60 s" in capsys.readouterr().err


def test_an_unexpected_exception_prints_one_error_line_and_returns_4(capsys):
    getter = fake_getter(error=RuntimeError("boom"))
    assert main(["--list-resources"], connection_getter=getter) == 4
    assert capsys.readouterr().err == "Error: RuntimeError: boom\n"


@pytest.mark.parametrize(
    "argv",
    [
        ["--list-resources", "--k", "3"],
        ["--list-resources", "--doc-type", "primary"],
        ["--read-resource", "eai://x", "--show-hits"],
        ["--list-resources", "--question", "anything"],
        ["--list-resources", "--read-resource", "eai://x"],
        ["--read-resource"],
    ],
)
def test_option_combinations_that_do_not_fit_exit_2(argv, capsys):
    getter = fake_getter()
    with pytest.raises(SystemExit) as caught:
        main(argv, connection_getter=getter)
    assert caught.value.code == 2
    assert getter.requests == []
    assert getter.calls == []


def test_the_help_lists_the_resource_options():
    done = subprocess.run(
        [sys.executable, "-m", "eai.mcp.client", "--help"],
        env={"PATH": "/usr/bin:/usr/local/bin", "PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert "--list-resources" in done.stdout
    assert "--read-resource" in done.stdout
    assert "--resource-timeout" in done.stdout
