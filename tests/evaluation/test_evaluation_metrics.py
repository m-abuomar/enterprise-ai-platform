"""Tests for src/eai/evaluation/metrics.py."""

import pytest

from eai.evaluation.golden_set import GoldenCase
from eai.evaluation.metrics import (
    CaseMetrics,
    hit_at_k,
    is_abstention,
    keyphrase_pass,
    recall_at_k,
    reciprocal_rank,
    relevant_flags,
    score_case,
    summarize,
)

SOURCES = ["a.md", "b.md", "a.md"]


CONTEXTS = ["no match", "alpha here", "Alpha and\nBETA"]  # only the third chunk is relevant


def test_keyphrase_pass_all_vs_any_and_case_insensitive():
    assert keyphrase_pass("The shape is VM.Standard.E2.1.Micro.", ["e2.1.micro"])
    assert not keyphrase_pass("a only", ["a", "b"])
    assert keyphrase_pass("a only", ["a", "b"], require_all=False)


def test_keyphrase_pass_rejects_empty_keyphrases():
    with pytest.raises(ValueError):
        keyphrase_pass("anything", [])


def test_is_abstention():
    assert is_abstention(
        "The context does not mention the specific Python version used for local development."
    )
    assert is_abstention("THE CONTEXT DOES NOT CONTAIN THAT.")
    assert not is_abstention("The OCI compute instance is provisioned as VM.Standard.E2.1.Micro.")


def test_relevant_flags_require_source_and_marker_and_collapse_whitespace():
    flags = relevant_flags(SOURCES, CONTEXTS, "a.md", ["alpha", "beta"])

    assert flags == [False, False, True]  # b.md has the marker but the wrong source
    assert relevant_flags(["a.md"], ["tail end\nof line"], "a.md", ["end of line"]) == [True]
    assert relevant_flags(["a.md"], ["line one\nline two"], "a.md", ["one two"]) == [False]


def test_hit_and_reciprocal_rank_respect_k():
    flags = [False, False, True]

    assert hit_at_k(flags) == 1.0
    assert hit_at_k(flags, k=2) == 0.0
    assert reciprocal_rank(flags) == pytest.approx(1 / 3)
    assert reciprocal_rank(flags, k=2) == 0.0
    assert reciprocal_rank([True, False]) == 1.0


def test_empty_retrieval_scores_zero():
    assert hit_at_k([]) == 0.0
    assert reciprocal_rank([]) == 0.0
    assert recall_at_k([], [], "a.md", ["alpha"]) == 0.0


def test_recall_counts_markers_found_in_relevant_chunks():
    assert recall_at_k(SOURCES, CONTEXTS, "a.md", ["alpha", "beta"]) == 1.0
    assert recall_at_k(SOURCES, CONTEXTS, "a.md", ["alpha", "gamma"]) == 0.5
    assert recall_at_k(SOURCES, CONTEXTS, "a.md", ["alpha", "beta"], k=2) == 0.0


def test_recall_and_flags_reject_mismatched_lengths():
    with pytest.raises(ValueError):
        recall_at_k(["a.md"], [], "a.md", ["alpha"])
    with pytest.raises(ValueError):
        relevant_flags(["a.md"], [], "a.md", ["alpha"])


def test_score_case_combines_generation_and_retrieval():
    case = GoldenCase(
        id="c",
        question="q",
        expected_source="a.md",
        chunk_markers=("alpha", "beta"),
        expected_keyphrases=("alpha",),
    )

    result = score_case(case, "It is alpha.", SOURCES, CONTEXTS)

    assert result == CaseMetrics(
        keyphrase_pass=True,
        abstained=False,
        hit=1.0,
        recall=1.0,
        reciprocal_rank=pytest.approx(1 / 3),
    )


def test_summarize_means_and_refuses_empty():
    results = [
        CaseMetrics(True, False, 1.0, 1.0, 1.0),
        CaseMetrics(False, True, 0.0, 0.5, 0.0),
    ]

    summary = summarize(results)

    assert summary["cases"] == 2.0
    assert summary["keyphrase_pass_rate"] == 0.5
    assert summary["abstain_rate"] == 0.5
    assert summary["hit_rate"] == 0.5
    assert summary["mean_recall"] == 0.75
    assert summary["mrr"] == 0.5
    with pytest.raises(ValueError):
        summarize([])


CASE = GoldenCase(
    id="c",
    question="q",
    expected_source="a.md",
    chunk_markers=("alpha", "beta"),
    expected_keyphrases=("alpha",),
)


def test_k_larger_than_the_result_count_behaves_like_no_limit():
    flags = [False, True]

    assert hit_at_k(flags, k=50) == hit_at_k(flags)
    assert reciprocal_rank(flags, k=50) == reciprocal_rank(flags) == 0.5
    sources, contexts = ["a.md", "a.md"], ["alpha", "beta"]
    assert recall_at_k(sources, contexts, "a.md", ["alpha", "beta"], k=50) == 1.0


def test_a_right_file_with_the_wrong_chunks_scores_zero_retrieval():
    # The oci-compute-shape case without the reranker: five chunks from the expected file,
    # none containing the evidence.
    metrics = score_case(CASE, "No idea.", ["a.md"] * 3, ["x", "y", "z"], k=5)

    assert (metrics.hit, metrics.recall, metrics.reciprocal_rank) == (0.0, 0.0, 0.0)
    assert metrics.keyphrase_pass is False


def test_score_case_with_nothing_retrieved_is_all_zero_but_still_detects_abstention():
    metrics = score_case(CASE, "The context does not contain that.", [], [], k=5)

    assert metrics.abstained is True
    assert (metrics.hit, metrics.recall, metrics.reciprocal_rank) == (0.0, 0.0, 0.0)


def test_summarize_averages_every_metric():
    perfect = score_case(CASE, "alpha", ["a.md"], ["alpha beta"], k=5)
    empty = score_case(CASE, "nothing", [], [], k=5)

    summary = summarize([perfect, empty])

    assert summary["cases"] == 2.0
    assert summary["keyphrase_pass_rate"] == pytest.approx(0.5)
    assert summary["hit_rate"] == pytest.approx(0.5)
    assert summary["mean_recall"] == pytest.approx(0.5)
    assert summary["mrr"] == pytest.approx(0.5)
