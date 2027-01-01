import pytest

from eai.evaluation.golden_set import (
    DEFAULT_GOLDEN_SET,
    GoldenSetError,
    load_golden_set,
)
from eai.evaluation.metrics import normalize_text
from eai.repo_paths import REPO_ROOT

VALID = """
cases:
  - id: a
    question: What is A?
    expected_source: a.md
    chunk_markers: [alpha]
    expected_keyphrases: [alpha, beta]
    tags: [t]
  - id: b
    question: What is B?
    expected_source: b.md
    chunk_markers: [bravo]
    expected_keyphrases: [bravo]
    known_failing: "not in the primary documents"
"""


def write(tmp_path, text):
    path = tmp_path / "golden.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_valid_file(tmp_path):
    cases = load_golden_set(write(tmp_path, VALID))

    assert [c.id for c in cases] == ["a", "b"]
    assert cases[0].chunk_markers == ("alpha",)
    assert cases[0].expected_keyphrases == ("alpha", "beta")
    assert cases[0].tags == ("t",)
    assert cases[0].known_failing is None
    assert cases[1].known_failing == "not in the primary documents"


def test_missing_file_raises(tmp_path):
    with pytest.raises(GoldenSetError, match="not found"):
        load_golden_set(tmp_path / "nope.yaml")


@pytest.mark.parametrize("text", ["cases: []\n", "- just\n- a list\n", "cases: nope\n", ""])
def test_empty_or_wrong_shape_raises(tmp_path, text):
    with pytest.raises(GoldenSetError):
        load_golden_set(write(tmp_path, text))


def test_missing_field_raises(tmp_path):
    text = "cases:\n  - id: a\n    question: q\n    expected_source: a.md\n    chunk_markers: [x]\n"
    with pytest.raises(GoldenSetError, match="missing field"):
        load_golden_set(write(tmp_path, text))


def test_unknown_field_raises(tmp_path):
    text = VALID.replace("tags: [t]", "tags: [t]\n    expected_keyphrase: typo")
    with pytest.raises(GoldenSetError, match="unknown field"):
        load_golden_set(write(tmp_path, text))


def test_duplicate_ids_raise(tmp_path):
    with pytest.raises(GoldenSetError, match="duplicate"):
        load_golden_set(write(tmp_path, VALID.replace("id: b", "id: a")))


def test_empty_marker_list_raises(tmp_path):
    with pytest.raises(GoldenSetError, match="must not be empty"):
        load_golden_set(
            write(tmp_path, VALID.replace("chunk_markers: [alpha]", "chunk_markers: []"))
        )


def test_default_path_is_outside_notes_and_resolves_to_a_real_file():
    assert DEFAULT_GOLDEN_SET.is_file()
    assert DEFAULT_GOLDEN_SET.parent.name == "eval"
    assert "notes" not in DEFAULT_GOLDEN_SET.parts  # notes/ is ingested into the index


def test_default_golden_set_loads_with_unique_ids():
    cases = load_golden_set()

    assert len(cases) >= 8
    assert len({c.id for c in cases}) == len(cases)


def test_default_golden_set_sources_exist_in_notes():
    notes = REPO_ROOT / "notes"
    for case in load_golden_set():
        assert (notes / case.expected_source).is_file(), case.id


def test_default_golden_set_markers_exist_in_their_source_notes():
    """A marker that is not in the expected note could never score a hit."""
    notes = REPO_ROOT / "notes"
    for case in load_golden_set():
        text = normalize_text((notes / case.expected_source).read_text(encoding="utf-8"))
        for marker in case.chunk_markers:
            assert normalize_text(marker) in text, (case.id, marker)
