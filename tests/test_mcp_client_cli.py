"""Tests for the command line of the MCP consumer (Story 2.3.3): a fake runner, no server.

Exit codes, option names and the printed layout are literals on purpose.
"""

import subprocess
import sys

import pytest

from eai.mcp_client.__main__ import main
from eai.mcp_client.consumer import (
    ConsumerResult,
    ConsumerTimeout,
    ServerStartFailed,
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


def fake_runner(result=RESULT, error=None):
    calls = []

    async def runner(question, **kwargs):
        calls.append((question, kwargs))
        if error is not None:
            raise error
        return result

    runner.calls = calls
    return runner


def test_success_prints_the_answer_and_the_unique_sources_and_returns_0(capsys):
    code = main(["--question", QUESTION], runner=fake_runner())
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out == (
        "No, it is redundant.\n\nSources:\n- dev-environment.md\n- gardening.md\n"
    )
    assert captured.err == ""


def test_the_options_reach_the_runner_with_the_default_timeouts(capsys):
    runner = fake_runner()
    main(["--question", QUESTION, "--k", "3", "--doc-type", "primary"], runner=runner)
    assert runner.calls == [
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
    runner = fake_runner()
    main(["--question", QUESTION], runner=runner)
    assert runner.calls[0][1]["k"] is None
    assert runner.calls[0][1]["doc_type"] is None


def test_the_timeout_options_reach_the_runner(capsys):
    runner = fake_runner()
    argv = ["--question", QUESTION, "--start-timeout", "1", "--search-timeout", "2"]
    main([*argv, "--ask-timeout", "3"], runner=runner)
    kwargs = runner.calls[0][1]
    assert (kwargs["start_timeout"], kwargs["search_timeout"], kwargs["ask_timeout"]) == (
        1.0,
        2.0,
        3.0,
    )


def test_show_hits_asks_for_hits_and_prints_them_after_the_sources(capsys):
    runner = fake_runner()
    code = main(["--question", QUESTION, "--show-hits"], runner=runner)
    captured = capsys.readouterr()
    assert code == 0
    assert runner.calls[0][1]["with_hits"] is True
    assert captured.out.endswith(
        "\nSearch hits (raw vector order):\n"
        "- dev-environment.md chunk 0 distance 0.3281\n"
        "- gardening.md chunk 0 distance 1.7056\n"
    )


def test_no_sources_prints_none(capsys):
    empty = ConsumerResult(answer="x", sources=[], contexts=[])
    main(["--question", QUESTION], runner=fake_runner(empty))
    assert capsys.readouterr().out == "x\n\nSources: (none)\n"


def test_a_tool_error_returns_1_and_prints_the_server_message_to_stderr(capsys):
    message = "Error executing tool ask: unknown doc_type 'nope'; use 'primary' or 'meta'"
    code = main(["--question", QUESTION], runner=fake_runner(error=ToolFailed(message)))
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert captured.err == f"Error: {message}\n"


def test_a_server_that_failed_to_start_returns_3(capsys):
    error = ServerStartFailed("the server closed the connection before answering")
    assert main(["--question", QUESTION], runner=fake_runner(error=error)) == 3
    assert "closed the connection" in capsys.readouterr().err


def test_a_timeout_returns_4(capsys):
    error = ConsumerTimeout("ask did not answer within 5 s")
    assert main(["--question", QUESTION], runner=fake_runner(error=error)) == 4
    assert capsys.readouterr().err == "Error: ask did not answer within 5 s\n"


def test_an_unexpected_result_returns_4(capsys):
    error = UnexpectedResult("ask returned no answer, sources or contexts")
    assert main(["--question", QUESTION], runner=fake_runner(error=error)) == 4


def test_a_missing_question_exits_2(capsys):
    with pytest.raises(SystemExit) as caught:
        main([], runner=fake_runner())
    assert caught.value.code == 2


def test_the_module_runs_and_prints_its_help():
    done = subprocess.run(
        [sys.executable, "-m", "eai.mcp_client", "--help"],
        env={"PATH": "/usr/bin:/usr/local/bin", "PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert "--question" in done.stdout
    assert "--show-hits" in done.stdout
