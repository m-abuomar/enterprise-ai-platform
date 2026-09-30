"""
Reciprocal Rank Fusion — combines a dense (vector) ranked list and a
sparse (BM25) ranked list into one. Rank-based, so vector distances
and BM25 scores never need normalising.

1.5.2 lab finding: naive equal-weighted RRF can make results WORSE
than vector alone when BM25's list is weak/irrelevant for a given
query (no rare-token overlap) — RRF sums evidence from both lists
rather than deferring to whichever did better. Not fixed here; flagged
for 1.5.4 as a possible weighted-fusion follow-up.
"""

from __future__ import annotations


def reciprocal_rank_fusion(rank_lists: list[list[str]], k: int = 60, n: int = 10) -> list[str]:
    """rank_lists: each a list of chunk.id strings, best match first.
    Returns fused chunk.id list, best match first."""
    scores: dict[str, float] = {}
    for lst in rank_lists:
        for rank, chunk_id in enumerate(lst, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)[:n]
