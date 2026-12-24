import pytest
from pydantic import ValidationError

from eai.evaluation.config_runner import (
    evaluate,
    resolve_dataset_path,
    resolve_k,
)
from eai.evaluation.golden_set import DEFAULT_GOLDEN_SET, REPO_ROOT, GoldenCase
from eai.settings import DEFAULT_CONFIG_PATH, AppConfig, EvaluationConfig
from eai.settings.overrides import apply_config_overrides

GOLDEN_YAML = """
version: 1
cases:
  - id: only-case
    question: What is alpha?
    expected_source: a.md
    chunk_markers: [alpha]
    expected_keyphrases: [alpha]
"""
RANKED = {
    "answer": "It is alpha.",
    "sources": ["b.md", "a.md"],
    "contexts": ["unrelated", "alpha text"],
}


def test_defaults():
    config = EvaluationConfig()

    assert config.dataset == "eval/golden_set.yaml"
    assert config.repeats == 1
    assert config.k is None


def test_real_config_yml_has_the_evaluation_section():
    # Non-empty-load assertion (1.5.7): a missing section would silently fall back to defaults.
    raw = DEFAULT_CONFIG_PATH.read_text()
    assert "\nevaluation:" in raw

    config = AppConfig.load(DEFAULT_CONFIG_PATH)

    assert config.evaluation.dataset == "eval/golden_set.yaml"
    assert config.evaluation.repeats == 1
    assert config.evaluation.k is None


def test_default_dataset_setting_resolves_to_the_real_golden_set():
    path = resolve_dataset_path(AppConfig.load(DEFAULT_CONFIG_PATH))

    assert path == DEFAULT_GOLDEN_SET
    assert path.is_file()


@pytest.mark.parametrize("field", ["repeats", "k"])
def test_non_positive_values_are_rejected(field):
    with pytest.raises(ValidationError):
        EvaluationConfig(**{field: 0})


def test_relative_dataset_resolves_from_the_repo_root_not_the_working_directory(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    config = AppConfig(evaluation=EvaluationConfig(dataset="eval/other.yaml"))

    assert resolve_dataset_path(config) == REPO_ROOT / "eval" / "other.yaml"


def test_absolute_dataset_is_used_as_given(tmp_path):
    target = tmp_path / "g.yaml"
    config = AppConfig(evaluation=EvaluationConfig(dataset=str(target)))

    assert resolve_dataset_path(config) == target


def test_k_falls_back_to_retrieval_top_k_and_an_explicit_k_wins():
    base = AppConfig.model_validate({"retrieval": {"top_k": 7}})
    explicit = AppConfig.model_validate({"retrieval": {"top_k": 7}, "evaluation": {"k": 2}})

    assert resolve_k(base) == 7
    assert resolve_k(explicit) == 2


def test_evaluate_reads_the_dataset_named_in_config(tmp_path):
    dataset = tmp_path / "g.yaml"
    dataset.write_text(GOLDEN_YAML)
    config = AppConfig.model_validate({"evaluation": {"dataset": str(dataset)}})
    asked = []

    def answer_fn(question):
        asked.append(question)
        return RANKED

    report = evaluate(config, answer_fn)

    assert asked == ["What is alpha?"]
    assert [r.case.id for r in report.results] == ["only-case"]


def test_config_k_reaches_the_metrics(tmp_path):
    dataset = tmp_path / "g.yaml"
    dataset.write_text(GOLDEN_YAML)

    def hit_with(raw):
        config = AppConfig.model_validate({"evaluation": {"dataset": str(dataset), **raw}})
        return evaluate(config, lambda question: RANKED).results[0].metrics.hit

    # The relevant chunk is at rank 2: invisible at k=1, found at k=2.
    assert hit_with({"k": 1}) == 0.0
    assert hit_with({"k": 2}) == 1.0


def test_evaluate_without_k_uses_retrieval_top_k(tmp_path):
    dataset = tmp_path / "g.yaml"
    dataset.write_text(GOLDEN_YAML)
    config = AppConfig.model_validate(
        {"retrieval": {"top_k": 1}, "evaluation": {"dataset": str(dataset)}}
    )

    result = evaluate(config, lambda question: RANKED).results[0]

    assert result.metrics.hit == 0.0


def test_explicit_cases_bypass_the_dataset_file():
    case = GoldenCase(
        id="c",
        question="q",
        expected_source="a.md",
        chunk_markers=("alpha",),
        expected_keyphrases=("alpha",),
    )
    config = AppConfig.model_validate({"evaluation": {"dataset": "/does/not/exist.yaml"}})

    report = evaluate(config, lambda question: RANKED, cases=[case])

    assert report.results[0].case.id == "c"


def test_apply_config_overrides_replaces_top_k_and_candidate_depth_on_a_copy():
    base = AppConfig()

    changed = apply_config_overrides(base, top_k=3, candidate_depth=12)

    assert (changed.retrieval.top_k, changed.hybrid_search.candidate_depth) == (3, 12)
    assert (base.retrieval.top_k, base.hybrid_search.candidate_depth) == (5, 50)


def test_apply_config_overrides_without_depth_values_keeps_the_config_values():
    base = AppConfig.model_validate(
        {"retrieval": {"top_k": 7}, "hybrid_search": {"candidate_depth": 30}}
    )

    same = apply_config_overrides(base, mode="hybrid")

    assert (same.retrieval.top_k, same.hybrid_search.candidate_depth) == (7, 30)


def test_top_k_override_moves_the_metrics_cutoff_unless_k_is_given():
    base = AppConfig.model_validate({"retrieval": {"top_k": 7}})

    assert resolve_k(apply_config_overrides(base, top_k=3)) == 3
    assert resolve_k(apply_config_overrides(base, top_k=3, k=2)) == 2


@pytest.mark.parametrize("field", ["top_k", "candidate_depth"])
def test_non_positive_depth_overrides_are_rejected(field):
    with pytest.raises(ValidationError):
        apply_config_overrides(AppConfig(), **{field: 0})
