"""Tests for src/eai/mcp/server/failures.py."""

import pytest

from eai.mcp.server.failures import readable_errors


class Readable(Exception):
    pass


@pytest.mark.parametrize(
    "raised,message",
    [
        (NotImplementedError(), "this backend does not support the operation"),
        (ValueError("two\n lines"), "ValueError: two lines"),
    ],
)
def test_a_failure_is_re_raised_as_the_given_type(raised, message):
    with pytest.raises(Readable) as excinfo:
        with readable_errors(Readable):
            raise raised

    assert str(excinfo.value) == message
    assert excinfo.value.__cause__ is raised


@pytest.mark.parametrize("raised", [Readable("as is"), KeyError("passed through")])
def test_the_given_type_and_the_passthrough_types_are_left_alone(raised):
    with pytest.raises(type(raised)) as excinfo:
        with readable_errors(Readable, KeyError):
            raise raised

    assert excinfo.value is raised
