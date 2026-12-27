"""Judge-free metrics for RAG evaluation.

Generation: keyphrase check and an abstention flag. Retrieval: Hit@k, Recall@k and MRR over
the chunks the pipeline actually used. A chunk is RELEVANT when it comes from the expected
source document and contains at least one of the case's chunk markers (chunk ids are content
hashes and change with the text, so they are not used as a key).

Comparison ignores case and collapses whitespace, so a marker still matches when the note
wraps a line in the middle of the phrase.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from eai.evaluation.golden_set import GoldenCase
from eai.text import one_line

# Heuristic: phrases models use when the context lacks the answer.
ABSTAIN_PHRASES = (
    "does not mention",
    "does not contain",
    "do not contain",
    "doesn't mention",
    "doesn't contain",
    "not mentioned",
    "no information",
    "cannot find",
    "can't find",
    "unable to find",
)


@dataclass(frozen=True)
class CaseMetrics:
    keyphrase_pass: bool
    abstained: bool
    hit: float  # 1.0 if any relevant chunk is in the top k, else 0.0
    recall: float  # fraction of the chunk markers found in relevant top-k chunks
    reciprocal_rank: float  # 1 / rank of the first relevant chunk, 0.0 if none


def normalize_text(text: str) -> str:
    """Casefold and collapse whitespace: the one matching rule shared by metrics and guards."""
    return one_line(text).casefold()


def keyphrase_pass(answer: str, keyphrases: Sequence[str], *, require_all: bool = True) -> bool:
    if not keyphrases:
        raise ValueError("keyphrases must not be empty")
    haystack = normalize_text(answer)
    found = [normalize_text(phrase) in haystack for phrase in keyphrases]
    return all(found) if require_all else any(found)


def is_abstention(answer: str) -> bool:
    """True when the answer says the context lacks the information (a heuristic)."""
    text = normalize_text(answer)
    return any(phrase in text for phrase in ABSTAIN_PHRASES)


def relevant_flags(
    sources: Sequence[str],
    contexts: Sequence[str],
    expected_source: str,
    markers: Sequence[str],
) -> list[bool]:
    """One flag per retrieved chunk, in retrieval order."""
    if len(sources) != len(contexts):
        raise ValueError("sources and contexts must have the same length")
    wanted = [normalize_text(marker) for marker in markers]
    return [
        source == expected_source and any(marker in normalize_text(text) for marker in wanted)
        for source, text in zip(sources, contexts, strict=True)
    ]


def hit_at_k(flags: Sequence[bool], k: int | None = None) -> float:
    window = flags if k is None else flags[:k]
    return 1.0 if any(window) else 0.0


def reciprocal_rank(flags: Sequence[bool], k: int | None = None) -> float:
    window = flags if k is None else flags[:k]
    for index, flag in enumerate(window):
        if flag:
            return 1.0 / (index + 1)
    return 0.0


def recall_at_k(
    sources: Sequence[str],
    contexts: Sequence[str],
    expected_source: str,
    markers: Sequence[str],
    k: int | None = None,
) -> float:
    """Fraction of markers found in top-k chunks that come from the expected source."""
    if not markers:
        raise ValueError("markers must not be empty")
    if len(sources) != len(contexts):
        raise ValueError("sources and contexts must have the same length")
    pairs = list(zip(sources, contexts, strict=True))
    window = pairs if k is None else pairs[:k]
    texts = [normalize_text(text) for source, text in window if source == expected_source]
    found = sum(1 for marker in markers if any(normalize_text(marker) in text for text in texts))
    return found / len(markers)


def score_case(
    case: GoldenCase,
    answer: str,
    sources: Sequence[str],
    contexts: Sequence[str],
    k: int | None = None,
) -> CaseMetrics:
    flags = relevant_flags(sources, contexts, case.expected_source, case.chunk_markers)
    return CaseMetrics(
        keyphrase_pass=keyphrase_pass(answer, case.expected_keyphrases),
        abstained=is_abstention(answer),
        hit=hit_at_k(flags, k),
        recall=recall_at_k(sources, contexts, case.expected_source, case.chunk_markers, k),
        reciprocal_rank=reciprocal_rank(flags, k),
    )


def summarize(results: Sequence[CaseMetrics]) -> dict[str, float]:
    """Means over cases. Refuses to summarize nothing."""
    if not results:
        raise ValueError("cannot summarize an empty result list")
    n = len(results)
    return {
        "cases": float(n),
        "keyphrase_pass_rate": sum(r.keyphrase_pass for r in results) / n,
        "abstain_rate": sum(r.abstained for r in results) / n,
        "hit_rate": sum(r.hit for r in results) / n,
        "mean_recall": sum(r.recall for r in results) / n,
        "mrr": sum(r.reciprocal_rank for r in results) / n,
    }
