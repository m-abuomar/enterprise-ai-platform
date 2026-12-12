import pytest

from eai.evaluation.golden_set import GoldenCase
from eai.evaluation.metrics import hit_at_k, recall_at_k, reciprocal_rank, score_case, summarize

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
