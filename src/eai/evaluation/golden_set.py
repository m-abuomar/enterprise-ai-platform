"""Golden dataset for RAG evaluation: loading and validation.

The file lives in eval/ (outside notes/, which is ingested into the index) and its default
path is anchored to the repository root from this module's location, never to the working
directory.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from eai.repo_root import find_repo_root

REPO_ROOT = find_repo_root(Path(__file__))
DEFAULT_GOLDEN_SET = REPO_ROOT / "eval" / "golden_set.yaml"

_REQUIRED = ("id", "question", "expected_source", "chunk_markers", "expected_keyphrases")
_OPTIONAL = ("tags", "known_failing")


class GoldenSetError(ValueError):
    """The golden dataset is missing, empty or malformed."""


@dataclass(frozen=True)
class GoldenCase:
    id: str
    question: str
    expected_source: str  # filename of the document that holds the answer
    chunk_markers: tuple[str, ...]  # text a relevant chunk from that document must contain
    expected_keyphrases: tuple[str, ...]  # every phrase must appear in the generated answer
    tags: tuple[str, ...] = ()
    known_failing: str | None = None  # reason this case is expected to fail


def _text(case_id: str, field: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GoldenSetError(f"case {case_id!r}: {field} must be a non-empty string")
    return value.strip()


def _text_list(case_id: str, field: str, value: object, *, allow_empty: bool = False):
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise GoldenSetError(f"case {case_id!r}: {field} must be a list of non-empty strings")
    if not value and not allow_empty:
        raise GoldenSetError(f"case {case_id!r}: {field} must not be empty")
    return tuple(v.strip() for v in value)


def _parse_case(raw: object, position: int) -> GoldenCase:
    if not isinstance(raw, dict):
        raise GoldenSetError(f"case #{position}: expected a mapping, got {type(raw).__name__}")
    case_id = str(raw.get("id", f"#{position}"))
    missing = [name for name in _REQUIRED if name not in raw]
    if missing:
        raise GoldenSetError(f"case {case_id!r}: missing field(s) {missing}")
    unknown = sorted(set(raw) - set(_REQUIRED) - set(_OPTIONAL))
    if unknown:
        raise GoldenSetError(f"case {case_id!r}: unknown field(s) {unknown}")
    known_failing = raw.get("known_failing")
    if known_failing is not None:
        known_failing = _text(case_id, "known_failing", known_failing)
    return GoldenCase(
        id=_text(case_id, "id", raw["id"]),
        question=_text(case_id, "question", raw["question"]),
        expected_source=_text(case_id, "expected_source", raw["expected_source"]),
        chunk_markers=_text_list(case_id, "chunk_markers", raw["chunk_markers"]),
        expected_keyphrases=_text_list(case_id, "expected_keyphrases", raw["expected_keyphrases"]),
        tags=_text_list(case_id, "tags", raw.get("tags", []), allow_empty=True),
        known_failing=known_failing,
    )


def load_golden_set(path: str | Path | None = None) -> list[GoldenCase]:
    """Load and validate the golden dataset.

    Raises GoldenSetError if the file is missing, empty or malformed, or has duplicate ids.
    Never returns an empty list.
    """
    file = Path(path) if path is not None else DEFAULT_GOLDEN_SET
    if not file.is_file():
        raise GoldenSetError(f"golden set not found: {file}")
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise GoldenSetError(f"{file}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise GoldenSetError(f"{file}: expected a mapping with a 'cases' list")
    if not data["cases"]:
        raise GoldenSetError(f"{file}: no cases found")
    cases = [_parse_case(raw, position) for position, raw in enumerate(data["cases"], start=1)]
    seen: set[str] = set()
    for case in cases:
        if case.id in seen:
            raise GoldenSetError(f"{file}: duplicate case id {case.id!r}")
        seen.add(case.id)
    return cases
