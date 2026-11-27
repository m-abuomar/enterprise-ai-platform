"""An exception no transport module maps ends as one Error line and exit code 4 (2.3.4).

No server and no network: the runners are fakes that raise.
"""

import builtins

import pytest

from eai.mcp.client.__main__ import main

# The bare name needs ruff's target version 3.11 (see tests/mcp_test_helpers.py).
ExceptionGroup = builtins.ExceptionGroup

ARGS = ["--question", "anything"]
URL_ARGS = ["--url", "http://h.example:1/mcp"]


@pytest.mark.parametrize(
    ("extra", "runner_name"),
    [([], "stdio_runner"), (URL_ARGS, "http_runner")],
)
def test_an_unexpected_exception_prints_one_error_line_and_returns_4(extra, runner_name, capsys):
    async def failing(question, *args, **options):
        raise ValueError("boom")

    code = main(ARGS + extra, **{runner_name: failing})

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
    def interrupted(question, *args, **options):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        main(ARGS, stdio_runner=interrupted)
