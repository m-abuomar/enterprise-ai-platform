"""Whether a model's answer can be used."""

import re

from eai.text import one_line

# File names of the indexed formats, and the words a bare citation puts around them.
_FILE_NAME = re.compile(r"[\w./-]+\.(?:md|txt|pdf|docx)\b", re.IGNORECASE)
_CITATION_WORDS = re.compile(r"\b(?:sources?|files?|and)\b", re.IGNORECASE)


def answer_problem(answer: str) -> str | None:
    """Why a model's answer cannot be used, or None: it is empty or only names source files."""
    if not answer.strip():
        return "The model returned an empty answer."
    rest, names = _FILE_NAME.subn(" ", answer)
    if names and not re.search(r"\w", _CITATION_WORDS.sub(" ", rest)):
        return f"The answer only names its sources: {one_line(answer)[:200]!r}"
    return None
