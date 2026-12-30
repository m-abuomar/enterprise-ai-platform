"""Plan, summarize, format and store evaluation runs. Needs no services.

A "combination" is one retrieval mode plus reranker on/off. A ComboRun holds the reports of
one combination, one report per repeat.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from eai.evaluation.golden_set import REPO_ROOT
from eai.evaluation.metrics import summarize
from eai.evaluation.runner import CaseResult, EvaluationError, EvaluationReport
from eai.settings import AppConfig, RetrievalMode

RESULTS_DIR = REPO_ROOT / "eval" / "results"  # git-ignored
ALL_MODES = tuple(mode.value for mode in RetrievalMode)
SCHEMA_VERSION = 1
STATUSES = ("pass", "fail", "xfail", "xpass", "error")


@dataclass(frozen=True)
class Combination:
    mode: str
    reranker: bool

    @property
    def label(self) -> str:
        return f"{self.mode}/{'rerank' if self.reranker else 'no-rerank'}"


def resolve_combinations(
    config: AppConfig,
    *,
    modes: list[str] | None = None,
    rerank: str | None = None,
    compare: bool = False,
) -> tuple[list[Combination], list[tuple[str, str]]]:
    """Decide which (mode, reranker) combinations to run.

    Returns (combinations, skipped); every skipped combination comes with a reason, so
    nothing is dropped silently. With compare=True the whole matrix is planned and the
    combinations the pipeline rejects (mode=all without the reranker) are reported as
    skipped; asking for such a combination explicitly is an error.
    """
    if compare:
        mode_list = list(ALL_MODES)
        rerankers = [False, True]
    else:
        mode_list = list(dict.fromkeys(modes)) if modes else [config.retrieval.mode.value]
        if rerank is None:
            rerankers = [config.reranker.enabled]
        elif rerank == "both":
            rerankers = [False, True]
        elif rerank in ("on", "off"):
            rerankers = [rerank == "on"]
        else:
            raise EvaluationError(f"unknown rerank setting {rerank!r} (on, off or both)")
    for mode in mode_list:
        try:
            RetrievalMode(mode)
        except ValueError:
            raise EvaluationError(
                f"unknown retrieval mode {mode!r}: use {', '.join(ALL_MODES)}"
            ) from None
    if config.vector_db != "chroma":
        needing_chroma = [mode for mode in mode_list if mode != "vector"]
        if needing_chroma:
            raise EvaluationError(
                f"modes {needing_chroma} need get_all_chunks(), which only the Chroma adapter "
                f"has (vector_db is {config.vector_db!r})"
            )
    combinations: list[Combination] = []
    skipped: list[tuple[str, str]] = []
    for mode in mode_list:
        for reranker in rerankers:
            combination = Combination(mode, reranker)
            if mode == "all" and not reranker:
                if compare:
                    skipped.append((combination.label, "mode=all requires the reranker"))
                    continue
                raise EvaluationError("mode=all requires the reranker (use --rerank on)")
            combinations.append(combination)
    if not combinations:
        raise EvaluationError("no runnable combinations")
    return combinations, skipped


@dataclass(frozen=True)
class ComboRun:
    combination: Combination
    reports: tuple[EvaluationReport, ...]

    @property
    def repeats(self) -> int:
        return len(self.reports)

    def statuses_by_case(self) -> dict[str, list[str]]:
        statuses: dict[str, list[str]] = {}
        for report in self.reports:
            for result in report.results:
                statuses.setdefault(result.case.id, []).append(result.status)
        return statuses

    def majority_status(self) -> dict[str, str]:
        """Most common status per case across repeats (ties go to the first seen)."""
        return {
            case_id: Counter(statuses).most_common(1)[0][0]
            for case_id, statuses in self.statuses_by_case().items()
        }

    def inconsistent_cases(self) -> list[str]:
        return [cid for cid, statuses in self.statuses_by_case().items() if len(set(statuses)) > 1]

    @property
    def counts(self) -> dict[str, int]:
        counts = dict.fromkeys(STATUSES, 0)
        for status in self.majority_status().values():
            counts[status] += 1
        return counts

    @property
    def summary(self) -> dict[str, float] | None:
        """Metric means pooled over all repeats, scored cases only, known_failing excluded."""
        scored = [
            (result.case.id, result.metrics)
            for report in self.reports
            for result in report.results
            if result.metrics is not None and result.case.known_failing is None
        ]
        if not scored:
            return None
        summary = summarize([metrics for _, metrics in scored])
        summary["cases"] = float(len({case_id for case_id, _ in scored}))
        return summary

    @property
    def ok(self) -> bool:
        return all(report.ok for report in self.reports)


_COLUMNS = (
    ("keyphrase_pass_rate", "kp"),
    ("hit_rate", "hit"),
    ("mean_recall", "recall"),
    ("mrr", "mrr"),
)


def format_summary(runs: list[ComboRun]) -> str:
    """One row per combination: status counts, metric means and the number of flaky cases."""
    width = max(len("combination"), *(len(run.combination.label) for run in runs))
    head = f"{'combination':<{width}}  pass fail xfail xpass error  " + "  ".join(
        f"{short:>6}" for _, short in _COLUMNS
    )
    lines = [head + "  flaky"]
    for run in runs:
        counts = run.counts
        summary = run.summary
        metrics = "  ".join(
            f"{summary[key]:>6.2f}" if summary else f"{'-':>6}" for key, _ in _COLUMNS
        )
        lines.append(
            f"{run.combination.label:<{width}}  "
            f"{counts['pass']:>4} {counts['fail']:>4} {counts['xfail']:>5} "
            f"{counts['xpass']:>5} {counts['error']:>5}  {metrics}  "
            f"{len(run.inconsistent_cases()):>5}"
        )
    return "\n".join(lines)


_SYMBOLS = {"pass": "ok", "fail": "FAIL", "xfail": "xfail", "xpass": "XPASS", "error": "ERROR"}


def format_case_matrix(runs: list[ComboRun]) -> str:
    """Cases down, combinations across. A trailing ~ marks a case whose repeats disagreed."""
    case_ids = list(runs[0].statuses_by_case())
    id_width = max(len("case"), *(len(case_id) for case_id in case_ids))
    col_widths = [max(len(run.combination.label), 7) for run in runs]
    header = f"{'case':<{id_width}}  " + "  ".join(
        f"{run.combination.label:<{w}}" for run, w in zip(runs, col_widths, strict=True)
    )
    lines = [header]
    for case_id in case_ids:
        cells = []
        for run, width in zip(runs, col_widths, strict=True):
            symbol = _SYMBOLS[run.majority_status()[case_id]]
            if case_id in run.inconsistent_cases():
                symbol += "~"
            cells.append(f"{symbol:<{width}}")
        lines.append(f"{case_id:<{id_width}}  " + "  ".join(cells))
    return "\n".join(lines)


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _case_payload(result: CaseResult) -> dict[str, Any]:
    return {
        "id": result.case.id,
        "status": result.status,
        "known_failing": result.case.known_failing,
        "answer": result.answer,
        "sources": list(result.sources),  # chunk texts are left out to keep files small
        "metrics": asdict(result.metrics) if result.metrics is not None else None,
        "error": result.error,
    }


def build_payload(
    *,
    config: AppConfig,
    dataset: Path,
    k: int,
    repeats: int,
    runs: list[ComboRun],
    skipped: list[tuple[str, str]],
    started_at: datetime,
    finished_at: datetime,
    pipeline: str = "plain",
) -> dict[str, Any]:
    """A JSON-ready record of one evaluation session (config, settings, every answer)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "dataset": _display_path(dataset),
        "pipeline": pipeline,
        "k": k,
        "repeats": repeats,
        "config": config.model_dump(mode="json"),
        "skipped": [{"combination": label, "reason": reason} for label, reason in skipped],
        "runs": [
            {
                "combination": {
                    "mode": run.combination.mode,
                    "reranker": run.combination.reranker,
                    "label": run.combination.label,
                },
                "ok": run.ok,
                "counts": run.counts,
                "summary": run.summary,
                "inconsistent_cases": run.inconsistent_cases(),
                "repeats": [
                    {"cases": [_case_payload(result) for result in report.results]}
                    for report in run.reports
                ],
            }
            for run in runs
        ],
    }


def default_output_path(now: datetime, tag: str | None = None) -> Path:
    suffix = f"-{re.sub(r'[^A-Za-z0-9._-]+', '-', tag).strip('-')}" if tag else ""
    return RESULTS_DIR / f"{now:%Y%m%dT%H%M%SZ}{suffix}.json"


def write_results(payload: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
