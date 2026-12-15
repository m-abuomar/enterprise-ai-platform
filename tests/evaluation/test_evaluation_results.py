import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from eai.evaluation.golden_set import REPO_ROOT, GoldenCase
from eai.evaluation.results import (
    RESULTS_DIR,
    Combination,
    ComboRun,
    build_payload,
    default_output_path,
    format_case_matrix,
    format_summary,
    resolve_combinations,
    write_results,
)
from eai.evaluation.runner import EvaluationError, run_evaluation
from eai.settings import AppConfig
from eai.settings.overrides import apply_config_overrides

GOOD = {"answer": "It is alpha.", "sources": ["a.md"], "contexts": ["alpha text"]}
BAD = {"answer": "No idea.", "sources": ["a.md"], "contexts": ["alpha text"]}


def make_case(case_id, *, known_failing=None):
    return GoldenCase(
        id=case_id,
        question=f"question {case_id}",
        expected_source="a.md",
        chunk_markers=("alpha",),
        expected_keyphrases=("alpha",),
        known_failing=known_failing,
    )


def make_report(cases, answers):
    return run_evaluation(cases, lambda q: answers[q.removeprefix("question ")])


def make_config(**sections):
    return AppConfig.model_validate(sections)


# --- resolve_combinations ---------------------------------------------------------------------


def test_default_combination_comes_from_config():
    config = make_config(retrieval={"mode": "hybrid"}, reranker={"enabled": True})

    combos, skipped = resolve_combinations(config)

    assert combos == [Combination("hybrid", True)]
    assert skipped == []


def test_modes_are_deduplicated_and_rerank_both_runs_off_then_on():
    combos, _ = resolve_combinations(
        make_config(), modes=["vector", "hybrid", "vector"], rerank="both"
    )

    assert [c.label for c in combos] == [
        "vector/no-rerank",
        "vector/rerank",
        "hybrid/no-rerank",
        "hybrid/rerank",
    ]


def test_compare_plans_the_whole_matrix_and_reports_what_it_skips():
    combos, skipped = resolve_combinations(make_config(), compare=True)

    assert len(combos) == 7
    assert Combination("all", False) not in combos
    assert skipped == [("all/no-rerank", "mode=all requires the reranker")]


def test_asking_for_all_without_the_reranker_is_an_error_not_a_skip():
    with pytest.raises(EvaluationError, match="requires the reranker"):
        resolve_combinations(make_config(), modes=["all"], rerank="off")


def test_unknown_rerank_setting_and_unknown_mode_are_errors():
    with pytest.raises(EvaluationError, match="rerank"):
        resolve_combinations(make_config(), rerank="maybe")
    with pytest.raises(EvaluationError, match="unknown retrieval mode"):
        resolve_combinations(make_config(), modes=["fuzzy"])


def test_modes_other_than_vector_need_chroma():
    config = make_config(vector_db="qdrant")

    with pytest.raises(EvaluationError, match="Chroma"):
        resolve_combinations(config, modes=["hybrid"])
    with pytest.raises(EvaluationError, match="Chroma"):
        resolve_combinations(config, compare=True)
    combos, _ = resolve_combinations(config, modes=["vector"])
    assert combos == [Combination("vector", False)]


# --- ComboRun ---------------------------------------------------------------------------------


def flaky_run():
    cases = [make_case("steady"), make_case("flaky"), make_case("xf", known_failing="why")]
    first = make_report(cases, {"steady": GOOD, "flaky": GOOD, "xf": BAD})
    second = make_report(cases, {"steady": GOOD, "flaky": BAD, "xf": BAD})
    third = make_report(cases, {"steady": GOOD, "flaky": GOOD, "xf": BAD})
    return ComboRun(Combination("vector", True), (first, second, third))


def test_majority_status_and_inconsistent_cases_across_repeats():
    run = flaky_run()

    assert run.repeats == 3
    assert run.majority_status() == {"steady": "pass", "flaky": "pass", "xf": "xfail"}
    assert run.inconsistent_cases() == ["flaky"]
    assert run.counts == {"pass": 2, "fail": 0, "xfail": 1, "xpass": 0, "error": 0}


def test_ok_requires_every_repeat_to_be_ok():
    assert not flaky_run().ok


def test_summary_pools_repeats_counts_each_case_once_and_skips_known_failing():
    summary = flaky_run().summary

    assert summary["cases"] == 2.0
    assert summary["keyphrase_pass_rate"] == pytest.approx(5 / 6)


def test_summary_is_none_when_nothing_was_scored():
    report = make_report([make_case("xf", known_failing="why")], {"xf": BAD})

    assert ComboRun(Combination("vector", True), (report,)).summary is None


# --- formatting -------------------------------------------------------------------------------


def two_combo_runs():
    cases = [make_case("p"), make_case("f"), make_case("xf", known_failing="why")]
    report = make_report(cases, {"p": GOOD, "f": BAD, "xf": BAD})
    return [
        ComboRun(Combination("vector", False), (report,)),
        flaky_run(),
    ]


def test_summary_table_has_a_row_per_combination_with_counts():
    table = format_summary(two_combo_runs())

    lines = table.splitlines()
    assert "combination" in lines[0] and "flaky" in lines[0]
    assert lines[1].startswith("vector/no-rerank")
    assert lines[2].startswith("vector/rerank")
    assert lines[2].rstrip().endswith("1")  # one flaky case


def test_case_matrix_marks_failures_and_inconsistent_cases():
    cases = [make_case("p"), make_case("f"), make_case("xf", known_failing="why")]
    report = make_report(cases, {"p": GOOD, "f": BAD, "xf": BAD})
    runs = [ComboRun(Combination("vector", False), (report,))]

    matrix = format_case_matrix(runs)

    rows = {line.split()[0]: line for line in matrix.splitlines()}
    assert "ok" in rows["p"]
    assert "FAIL" in rows["f"]
    assert "xfail" in rows["xf"]
    assert "~" in format_case_matrix([flaky_run()])


# --- payload and files -----------------------------------------------------------------------


def test_payload_is_json_serializable_and_complete(tmp_path):
    run = flaky_run()
    config = make_config(llm={"keep_alive": "10m"})
    started = datetime(2026, 10, 10, 1, 2, 3, tzinfo=UTC)

    payload = build_payload(
        config=config,
        dataset=REPO_ROOT / "eval" / "golden_set.yaml",
        k=5,
        repeats=3,
        runs=[run],
        skipped=[("all/no-rerank", "mode=all requires the reranker")],
        started_at=started,
        finished_at=started,
    )
    loaded = json.loads(json.dumps(payload))

    assert loaded["schema_version"] == 1
    assert loaded["dataset"] == "eval/golden_set.yaml"
    assert loaded["config"]["llm"]["keep_alive"] == "10m"
    assert loaded["skipped"] == [
        {"combination": "all/no-rerank", "reason": "mode=all requires the reranker"}
    ]
    only = loaded["runs"][0]
    assert only["combination"] == {"mode": "vector", "reranker": True, "label": "vector/rerank"}
    assert only["inconsistent_cases"] == ["flaky"]
    assert len(only["repeats"]) == 3
    first_case = only["repeats"][0]["cases"][0]
    assert first_case["id"] == "steady"
    assert first_case["metrics"]["keyphrase_pass"] is True
    assert "contexts" not in first_case


def test_default_output_path_is_under_the_results_dir_and_the_tag_is_sanitized():
    now = datetime(2026, 10, 10, 1, 2, 3, tzinfo=UTC)

    assert default_output_path(now) == RESULTS_DIR / "20261010T010203Z.json"
    assert default_output_path(now, "my run/1") == RESULTS_DIR / "20261010T010203Z-my-run-1.json"
    assert RESULTS_DIR == REPO_ROOT / "eval" / "results"


def test_write_results_creates_missing_directories(tmp_path):
    target = tmp_path / "deep" / "dir" / "out.json"

    written = write_results({"a": 1}, target)

    assert written == target
    assert json.loads(target.read_text()) == {"a": 1}


# --- apply_config_overrides ------------------------------------------------------------------


def test_apply_config_overrides_replaces_only_what_is_given_and_leaves_the_original_alone():
    base = make_config(retrieval={"mode": "vector", "top_k": 7}, reranker={"enabled": True})

    changed = apply_config_overrides(
        base, mode="hybrid", reranker=False, keep_alive="10m", k=3, repeats=2, dataset="x.yaml"
    )

    assert changed.retrieval.mode.value == "hybrid"
    assert changed.retrieval.top_k == 7
    assert changed.reranker.enabled is False
    assert changed.llm.keep_alive == "10m"
    assert (changed.evaluation.k, changed.evaluation.repeats) == (3, 2)
    assert changed.evaluation.dataset == "x.yaml"
    assert base.retrieval.mode.value == "vector"
    assert base.reranker.enabled is True
    assert base.llm.keep_alive == 0


def test_apply_config_overrides_accepts_falsy_values_and_no_arguments_changes_nothing():
    base = make_config(llm={"keep_alive": "10m"}, reranker={"enabled": True})

    changed = apply_config_overrides(base, keep_alive=0, reranker=False)

    assert changed.llm.keep_alive == 0
    assert changed.reranker.enabled is False
    assert apply_config_overrides(base) == base


def test_apply_config_overrides_validates_like_a_config_value():
    with pytest.raises(ValidationError):
        apply_config_overrides(make_config(), k=0)
    with pytest.raises(ValidationError):
        apply_config_overrides(make_config(), mode="fuzzy")
