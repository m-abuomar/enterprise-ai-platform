"""The text helpers of eai.text."""

from eai.text import one_line


def test_one_line_joins_whitespace_and_line_breaks():
    assert one_line("  a\n\t b  ") == "a b"
    assert one_line(ValueError("could not\nconnect")) == "could not connect"
