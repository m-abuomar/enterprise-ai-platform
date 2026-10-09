"""Run the golden set through the RAG pipeline and score it (judge-free).

The runner takes the pipeline as a plain function (question -> {"answer", "sources",
"contexts"}), so it depends on no config, adapter or LLM and is easy to test with fakes.
The CLI (1.6.4) binds answer_question to that shape.

Rules learned in 1.6.2: an empty retrieval aborts the run (an index damaged by a test run
once made 6 of 8 cases look broken), and a pipeline error is recorded as an error, never
as a score.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from eai.evaluation.golden_set import GoldenCase
from eai.evaluation.metrics import CaseMetrics, score_case, summarize

if TYPE_CHECKING:
    from eai.vector_db_adapters import VectorDBAdapter

AnswerFn = Callable[[str], Mapping[str, Any]]

EMPTY_INDEX_HINT = (
    "retrieval returned no chunks: the index is empty or the doc_type filter matched "
    "nothing. Run `make rag-demo` to re-index, then retry."
)


class EvaluationError(RuntimeError):
    """The evaluation cannot produce trustworthy numbers (for example an empty index)."""


@dataclass(frozen=True)
class CaseResult:
    case: GoldenCase
    answer: str
    sources: tuple[str, ...]
    contexts: tuple[str, ...]
    metrics: CaseMetrics | None  # None when the pipeline raised an error
    error: str | None = None

    @property
    def status(self) -> str:
        """pass | fail | xfail | xpass | error (xfail/xpass mirror pytest for known_failing)."""
        if self.metrics is None:
            return "error"
        passed = self.metrics.keyphrase_pass
        if self.case.known_failing is None:
            return "pass" if passed else "fail"
        return "xpass" if passed else "xfail"


@dataclass(frozen=True)
class EvaluationReport:
    results: tuple[CaseResult, ...]

    @property
    def counts(self) -> dict[str, int]:
        counts = {"pass": 0, "fail": 0, "xfail": 0, "xpass": 0, "error": 0}
        for result in self.results:
            counts[result.status] += 1
        return counts

    @property
    def summary(self) -> dict[str, float] | None:
        """Metric means over scored cases that are not known_failing (None if there are none)."""
        scored = [
            r.metrics
            for r in self.results
            if r.metrics is not None and r.case.known_failing is None
        ]
        return summarize(scored) if scored else None

    @property
    def ok(self) -> bool:
        """True when nothing failed or errored. An xpass also makes this False: it means
        the known_failing marker is stale and should be investigated, not silently kept."""
        counts = self.counts
        return counts["fail"] == 0 and counts["error"] == 0 and counts["xpass"] == 0


def precheck_index(adapter: VectorDBAdapter, question: str, *, doc_type: str) -> None:
    """Raise EvaluationError unless a probe query returns a chunk at the given doc_type.

    Run this before spending minutes on generation: it catches an empty index or a
    doc_type filter that matches nothing.
    """
    try:
        result = adapter.query(question, k=1, doc_type=doc_type)
    except NotImplementedError as exc:
        raise EvaluationError(
            "this vector DB adapter does not support doc_type filtering, so the evaluation "
            "cannot run against it (Chroma only)"
        ) from exc
    if not result["documents"][0]:
        raise EvaluationError(f"doc_type={doc_type!r}: {EMPTY_INDEX_HINT}")


def _score(case: GoldenCase, raw: Mapping[str, Any], k: int | None) -> CaseResult:
    for key in ("answer", "sources", "contexts"):
        if key not in raw:
            raise EvaluationError(
                f"case {case.id!r}: the pipeline result has no {key!r} key "
                "(answer_question must return answer, sources and contexts)"
            )
    contexts = tuple(raw["contexts"])
    if not contexts:
        raise EvaluationError(f"case {case.id!r}: {EMPTY_INDEX_HINT}")
    sources = tuple(raw["sources"])
    answer = str(raw["answer"])
    metrics = score_case(case, answer, sources, contexts, k=k)
    return CaseResult(case=case, answer=answer, sources=sources, contexts=contexts, metrics=metrics)


def run_evaluation(
    cases: Iterable[GoldenCase],
    answer_fn: AnswerFn,
    *,
    k: int | None = None,
    on_result: Callable[[CaseResult], None] | None = None,
) -> EvaluationReport:
    """Run every case through answer_fn and score it.

    A pipeline exception becomes an "error" result and the run continues; an empty
    retrieval or a malformed result aborts with EvaluationError. on_result is called
    after each case (for progress output).
    """
    case_list = list(cases)
    if not case_list:
        raise EvaluationError("no cases to evaluate")
    results: list[CaseResult] = []
    for case in case_list:
        try:
            raw = answer_fn(case.question)
        except Exception as exc:  # the pipeline failed: record an error, never a score
            result = CaseResult(
                case=case,
                answer="",
                sources=(),
                contexts=(),
                metrics=None,
                error=f"{type(exc).__name__}: {exc}",
            )
        else:
            result = _score(case, raw, k)
        results.append(result)
        if on_result is not None:
            on_result(result)
    return EvaluationReport(results=tuple(results))
