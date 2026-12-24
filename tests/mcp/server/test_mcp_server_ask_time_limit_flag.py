"""The --ask-time-limit flag of the MCP server (Story 2.6.3).

Only the command line is tested here; AskLimiter has its own tests. Messages are literals on
purpose, so a change fails loudly.
"""

import pytest

from eai.mcp.server import app as app_module


def test_the_ask_time_limit_defaults_to_240_seconds():
    assert app_module.build_parser().parse_args([]).ask_time_limit == 240.0


def test_the_ask_time_limit_is_read_as_seconds():
    args = app_module.build_parser().parse_args(["--ask-time-limit", "1.5"])

    assert args.ask_time_limit == 1.5


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("abc", "not a number"),
        ("0", "positive"),
        ("-1", "positive"),
        ("nan", "positive"),
        ("inf", "positive"),
    ],
)
def test_the_ask_time_limit_must_be_a_positive_finite_number(raw, message, capsys):
    with pytest.raises(SystemExit) as exc:
        app_module.build_parser().parse_args(["--ask-time-limit", raw])

    assert exc.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(("argv", "expected"), [([], 3), (["--max-waiting", "0"], 0)])
def test_max_waiting_defaults_to_3_and_accepts_0(argv, expected):
    assert app_module.build_parser().parse_args(argv).max_waiting == expected


@pytest.mark.parametrize("value", ["-1", "1.5", "many"])
def test_max_waiting_rejects_other_values(value):
    with pytest.raises(SystemExit) as exit_info:
        app_module.build_parser().parse_args(["--max-waiting", value])

    assert exit_info.value.code == 2
