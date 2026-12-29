"""The text helpers of eai.text."""

import pytest

from eai.text import answer_problem, one_line


def test_one_line_joins_whitespace_and_line_breaks():
    assert one_line("  a\n\t b  ") == "a b"
    assert one_line(ValueError("could not\nconnect")) == "could not connect"


@pytest.mark.parametrize("answer", ["", "  \n "])
def test_an_empty_answer_is_a_problem(answer):
    assert answer_problem(answer) == "The model returned an empty answer."


@pytest.mark.parametrize(
    "answer",
    [
        "a.md",
        "A.MD",
        "[Source: dev-environment.md]",
        "Sources: notes/a.md, b.txt and c.pdf.",
        "Source file:\n- report.docx",
    ],
)
def test_an_answer_of_source_names_only_is_a_problem(answer):
    assert answer_problem(answer).startswith("The answer only names its sources: ")


def test_the_problem_quotes_at_most_200_characters_on_one_line():
    problem = answer_problem("a.md\n" * 100)

    assert "\n" not in problem
    assert len(problem) == len("The answer only names its sources: ") + 202  # the quotes


@pytest.mark.parametrize(
    "answer",
    [
        "Python 3.13 (a.md).",
        "No. [a.md]",
        "3.13",
        "host.docker.internal",
        "a.py",
        "Sources",
        "The source file",
    ],
)
def test_an_answer_with_other_content_is_accepted(answer):
    assert answer_problem(answer) is None
