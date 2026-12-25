"""The --ask-time-limit flag of the MCP server (Story 2.6.3).

Only the command line is tested here; CallLimiter has its own tests. Messages are literals on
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


@pytest.mark.parametrize(
    ("name", "default"),
    [
        ("ask_max_running", 1),
        ("ask_max_waiting", 3),
        ("search_time_limit", 240.0),
        ("search_max_running", 1),
        ("search_max_waiting", 10),
    ],
)
def test_the_limit_flags_have_their_defaults(name, default):
    assert getattr(app_module.build_parser().parse_args([]), name) == default


@pytest.mark.parametrize(
    "argv",
    [
        ["--ask-max-running", "0"],
        ["--search-max-running", "0"],
        ["--ask-max-waiting", "-1"],
        ["--search-max-waiting", "1.5"],
        ["--search-time-limit", "0"],
    ],
)
def test_the_limit_flags_reject_other_values(argv):
    with pytest.raises(SystemExit) as exit_info:
        app_module.build_parser().parse_args(argv)

    assert exit_info.value.code == 2


def test_waiting_may_be_turned_off():
    args = app_module.build_parser().parse_args(["--ask-max-waiting", "0"])

    assert args.ask_max_waiting == 0
