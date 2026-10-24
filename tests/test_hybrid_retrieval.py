"""Tests for eai/retrieval/hybrid.py — fusion logic tested in
isolation, independent of any live DB (per the Jira acceptance
criteria: 'verify merge logic directly')."""

from eai.retrieval.hybrid import reciprocal_rank_fusion


def test_rrf_prefers_item_ranked_well_in_both_lists():
    dense = ["a", "b", "c"]
    sparse = ["b", "a", "c"]
    fused = reciprocal_rank_fusion([dense, sparse], k=60, n=3)
    # "a" and "b" both appear near the top of both lists; "c" is last in both
    assert fused[-1] == "c"
    assert set(fused[:2]) == {"a", "b"}


def test_rrf_known_values_at_k_equals_one():
    """With k=1, score = 1/(1+rank) — easy to hand-check."""
    fused = reciprocal_rank_fusion([["x", "y"]], k=1, n=2)
    assert fused == ["x", "y"]  # rank 1 (score 0.5) beats rank 2 (score 0.333)


def test_rrf_respects_n():
    fused = reciprocal_rank_fusion([["a", "b", "c", "d"]], n=2)
    assert len(fused) == 2


def test_rrf_item_only_in_one_list_still_included():
    fused = reciprocal_rank_fusion([["a", "b"], ["c"]], n=3)
    assert set(fused) == {"a", "b", "c"}


def test_rrf_weak_second_list_can_drag_down_strong_first_list_item():
    """Documents the 1.5.3 finding: naive equal-weighted RRF can rank
    an item WORSE than it would alone, if the second list ranks it
    badly — not a bug, but a known trade-off worth a regression test
    so it's never 'fixed' by accident without a deliberate decision."""
    dense = ["target", "other1", "other2"]
    sparse = ["other1", "other2", "other3", "other4", "target"]  # target ranked last
    fused_with_sparse = reciprocal_rank_fusion([dense, sparse], k=60, n=5)
    fused_dense_only = reciprocal_rank_fusion([dense], k=60, n=5)
    assert fused_dense_only.index("target") < fused_with_sparse.index("target")
