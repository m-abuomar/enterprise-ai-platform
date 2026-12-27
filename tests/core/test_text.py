from eai.text import one_line


def test_line_breaks_and_repeated_spaces_become_one_space():
    assert one_line("  first\nsecond\t  third  ") == "first second third"


def test_an_exception_is_turned_into_its_message():
    assert one_line(ValueError("bad\nvalue")) == "bad value"
