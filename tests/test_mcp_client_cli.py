"""Tests for the command line of the MCP consumer (Story 2.3.3): a fake connection, no server.

Exit codes, option names and the printed layout are literals on purpose.
"""

import builtins
import subprocess
import sys

import pytest

from eai.mcp.client.__main__ import main
from eai.mcp.client.consumer import (
    ConsumerResult,
    ConsumerTimeout,
    ServerStartFailed,
    ServerUnreachable,
    ToolFailed,
    UnexpectedResult,
)
from tests.paths import SRC

QUESTION = "Should I create a venv inside the Dev Container?"
RESULT = ConsumerResult(
    answer="No, it is redundant.",
    sources=["dev-environment.md", "gardening.md", "dev-environment.md"],
    contexts=["first", "second", "third"],
    hits=[
        {"source": "dev-environment.md", "chunk_index": 0, "distance": 0.3281},
        {"source": "gardening.md", "chunk_index": 0, "distance": 1.7056},
    ],
)

# The bare name needs ruff's target version 3.11, so it comes from builtins.
ExceptionGroup = builtins.ExceptionGroup

ARGS = ["--question", "anything"]
URL_ARGS = ["--url", "http://h.example:1/mcp"]


def fake_connection_getter(result=RESULT, error=None):
    """A stand-in for get_connection: records the names asked for and the questions asked."""
    requests = []
    asks = []

    class FakeConnection:
        async def ask(self, question, **options):
            asks.append((question, options))
            if error is not None:
                raise error
            return result

    def getter(name, **settings):
        requests.append((name, settings))
        return FakeConnection()

    getter.requests = requests
    getter.asks = asks
    return getter


def test_success_prints_the_answer_and_the_unique_sources_and_returns_0(capsys):
    code = main(["--question", QUESTION], connection_getter=fake_connection_getter())
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out == (
        "No, it is redundant.\n\nSources:\n- dev-environment.md\n- gardening.md\n"
    )
    assert captured.err == ""


def test_the_options_reach_the_connection_with_the_default_timeouts(capsys):
    getter = fake_connection_getter()
    argv = ["--question", QUESTION, "--k", "3", "--doc-type", "primary"]
    main(argv, connection_getter=getter)
    assert getter.requests == [("stdio", {})]
    assert getter.asks == [
        (
            QUESTION,
            {
                "k": 3,
                "doc_type": "primary",
                "with_hits": False,
                "start_timeout": 150.0,
                "search_timeout": 60.0,
                "ask_timeout": 300.0,
            },
        )
    ]


def test_options_left_out_are_passed_as_none(capsys):
    getter = fake_connection_getter()
    main(["--question", QUESTION], connection_getter=getter)
    assert getter.asks[0][1]["k"] is None
    assert getter.asks[0][1]["doc_type"] is None


def test_the_timeout_options_reach_the_connection(capsys):
    getter = fake_connection_getter()
    argv = ["--question", QUESTION, "--start-timeout", "1", "--search-timeout", "2"]
    main([*argv, "--ask-timeout", "3"], connection_getter=getter)
    kwargs = getter.asks[0][1]
    assert (kwargs["start_timeout"], kwargs["search_timeout"], kwargs["ask_timeout"]) == (
        1.0,
        2.0,
        3.0,
    )


def test_show_hits_asks_for_hits_and_prints_them_after_the_sources(capsys):
    getter = fake_connection_getter()
    code = main(["--question", QUESTION, "--show-hits"], connection_getter=getter)
    captured = capsys.readouterr()
    assert code == 0
    assert getter.asks[0][1]["with_hits"] is True
    assert captured.out.endswith(
        "\nSearch hits (raw vector order):\n"
        "- dev-environment.md chunk 0 distance 0.3281\n"
        "- gardening.md chunk 0 distance 1.7056\n"
    )


def test_no_sources_prints_none(capsys):
    empty = ConsumerResult(answer="x", sources=[], contexts=[])
    main(["--question", QUESTION], connection_getter=fake_connection_getter(empty))
    assert capsys.readouterr().out == "x\n\nSources: (none)\n"


def test_a_tool_error_returns_1_and_prints_the_server_message_to_stderr(capsys):
    message = "Error executing tool ask: unknown doc_type 'nope'; use 'primary' or 'meta'"
    getter = fake_connection_getter(error=ToolFailed(message))
    code = main(["--question", QUESTION], connection_getter=getter)
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert captured.err == f"Error: {message}\n"


def test_a_server_that_failed_to_start_returns_3(capsys):
    error = ServerStartFailed("the server closed the connection before answering")
    getter = fake_connection_getter(error=error)
    assert main(["--question", QUESTION], connection_getter=getter) == 3
    assert "closed the connection" in capsys.readouterr().err


def test_a_timeout_returns_4(capsys):
    error = ConsumerTimeout("ask did not answer within 5 s")
    getter = fake_connection_getter(error=error)
    assert main(["--question", QUESTION], connection_getter=getter) == 4
    assert capsys.readouterr().err == "Error: ask did not answer within 5 s\n"


def test_an_unexpected_result_returns_4(capsys):
    error = UnexpectedResult("ask returned no answer, sources or contexts")
    getter = fake_connection_getter(error=error)
    assert main(["--question", QUESTION], connection_getter=getter) == 4


def test_a_missing_question_exits_2(capsys):
    with pytest.raises(SystemExit) as caught:
        main([], connection_getter=fake_connection_getter())
    assert caught.value.code == 2


def test_the_module_runs_and_prints_its_help():
    done = subprocess.run(
        [sys.executable, "-m", "eai.mcp.client", "--help"],
        env={"PATH": "/usr/bin:/usr/local/bin", "PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert "--question" in done.stdout
    assert "--show-hits" in done.stdout
    assert "--url" in done.stdout


def fake_http_runner(result=RESULT, error=None):
    calls = []

    async def runner(question, url, **kwargs):
        calls.append((question, url, kwargs))
        if error is not None:
            raise error
        return result

    runner.calls = calls
    return runner


def test_url_sends_the_question_the_url_and_the_options_to_the_http_runner_only(capsys):
    getter = fake_connection_getter()
    http_runner = fake_http_runner()
    argv = ["--question", QUESTION, "--url", "http://127.0.0.1:3001/mcp"]
    code = main(
        [*argv, "--k", "2", "--doc-type", "primary"],
        connection_getter=getter,
        http_runner=http_runner,
    )
    assert code == 0
    assert getter.requests == []
    assert http_runner.calls == [
        (
            QUESTION,
            "http://127.0.0.1:3001/mcp",
            {
                "k": 2,
                "doc_type": "primary",
                "with_hits": False,
                "start_timeout": 150.0,
                "search_timeout": 60.0,
                "ask_timeout": 300.0,
            },
        )
    ]
    assert capsys.readouterr().out == (
        "No, it is redundant.\n\nSources:\n- dev-environment.md\n- gardening.md\n"
    )


def test_without_url_the_http_runner_is_not_used(capsys):
    getter = fake_connection_getter()
    http_runner = fake_http_runner()
    assert main(["--question", QUESTION], connection_getter=getter, http_runner=http_runner) == 0
    assert getter.requests == [("stdio", {})]
    assert len(getter.asks) == 1
    assert http_runner.calls == []


def test_a_server_that_cannot_be_reached_returns_3_and_prints_the_message(capsys):
    message = "could not connect to http://127.0.0.1:3001/mcp (All connection attempts failed)"
    argv = ["--question", QUESTION, "--url", "http://127.0.0.1:3001/mcp"]
    code = main(argv, http_runner=fake_http_runner(error=ServerUnreachable(message)))
    captured = capsys.readouterr()
    assert code == 3
    assert captured.out == ""
    assert captured.err == f"Error: {message}\n"


# An exception no transport module maps ends as one Error line and exit code 4 (2.3.4).
@pytest.mark.parametrize("over_http", [False, True])
def test_an_unexpected_exception_prints_one_error_line_and_returns_4(over_http, capsys):
    async def failing(question, *args, **options):
        raise ValueError("boom")

    if over_http:
        code = main(ARGS + URL_ARGS, http_runner=failing)
    else:
        code = main(ARGS, connection_getter=fake_connection_getter(error=ValueError("boom")))

    captured = capsys.readouterr()
    assert code == 4
    assert captured.err == "Error: ValueError: boom\n"
    assert captured.out == ""


def test_the_exceptions_at_the_bottom_of_a_group_are_named(capsys):
    async def failing(question, *args, **options):
        raise ExceptionGroup(
            "outer",
            [ExceptionGroup("inner", [ValueError("a")]), TypeError("b")],
        )

    code = main(ARGS + URL_ARGS, http_runner=failing)

    captured = capsys.readouterr()
    assert code == 4
    assert captured.err == "Error: ValueError: a; TypeError: b\n"
    assert captured.out == ""


def test_ctrl_c_is_not_swallowed():
    getter = fake_connection_getter(error=KeyboardInterrupt())

    with pytest.raises(KeyboardInterrupt):
        main(ARGS, connection_getter=getter)
